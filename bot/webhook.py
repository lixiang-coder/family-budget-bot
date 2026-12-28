"""Lambda entry point: one Telegram update per call, sent by the webhook to the function's address.

The address is public, so every request must carry Telegram's secret token. Telegram sends an update
again unless it gets a 2xx answer in time:
- the database cannot be reached: the call fails before anything is done, and Telegram tries again;
- a handler fails: the user is told so (bot/handlers/errors.py) and the update counts as delivered,
  otherwise the retry would save what the user has already sent again;
- a copy of an update that is already saved: ignored (db/updates.py).

A call without an HTTP request comes from somebody with rights to the function in AWS. It manages the
webhook: {"task": "set_webhook", "url": "https://..."}, {"task": "delete_webhook"}, {"task": "webhook_info"}.
"""
import asyncio
import base64
import hashlib
import hmac
import json
import logging
import os
from functools import lru_cache
from typing import Any

import boto3
import httpx
from telegram import Update
from telegram.ext import Application, ApplicationBuilder
from telegram.request import HTTPXRequest

from bot.application import ALLOWED_UPDATES, register_handlers
from bot.config import Config, parse_user_ids
from db import pool

for _name in ("bot", "db"):
    logging.getLogger(_name).setLevel(logging.INFO)

logger = logging.getLogger(__name__)

SECRET_HEADER = "x-telegram-bot-api-secret-token"  # Lambda sends header names in lower case
TOKEN_PARAMETER = "telegram-token"
USER_IDS_PARAMETER = "allowed-user-ids"
DATABASE_TIMEOUT_SECONDS = 20
MAX_CONNECTIONS = 5  # updates that Telegram sends at once, so also Lambda processes

# Lambda keeps the process between calls, so the loop and the application are reused.
_loop = asyncio.new_event_loop()
_application: Application | None = None


class DatabaseUnavailableError(RuntimeError):
    """The original message is left out: it names the host and the user."""


@lru_cache(maxsize=1)
def load_settings() -> None:
    """Reads the bot's secrets from the Parameter Store, once per process."""
    prefix = os.environ["BOT_PARAMETERS_PREFIX"]
    names = [f"{prefix}/{TOKEN_PARAMETER}", f"{prefix}/{USER_IDS_PARAMETER}"]
    answer = boto3.client("ssm").get_parameters(Names=names, WithDecryption=True)
    if answer["InvalidParameters"]:
        raise RuntimeError(f"Missing in the Parameter Store: {', '.join(answer['InvalidParameters'])}")
    values = {parameter["Name"]: parameter["Value"] for parameter in answer["Parameters"]}
    Config.TELEGRAM_TOKEN = values[names[0]].strip()
    Config.ALLOWED_USER_IDS = parse_user_ids(values[names[1]])


def webhook_secret(token: str) -> str:
    """Made from the bot's token, so there is no second secret to keep. It does not reveal the token."""
    return hmac.new(token.encode(), b"telegram-webhook", hashlib.sha256).hexdigest()


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    load_settings()
    if "requestContext" not in event:
        return _loop.run_until_complete(_manage(event))
    if not _is_from_telegram(event):
        logger.warning("Rejected a request without the right secret token")
        return {"statusCode": 403}
    try:
        payload = json.loads(_body(event))
    except ValueError:
        return {"statusCode": 400}
    _loop.run_until_complete(_process(payload))
    return {"statusCode": 200}


def _is_from_telegram(event: dict[str, Any]) -> bool:
    received = event.get("headers", {}).get(SECRET_HEADER, "")
    return hmac.compare_digest(received.encode(), webhook_secret(Config.TELEGRAM_TOKEN).encode())


def _body(event: dict[str, Any]) -> bytes:
    body = event.get("body", "")
    return base64.b64decode(body) if event.get("isBase64Encoded") else body.encode()


async def _get_application() -> Application:
    global _application
    if _application is None:
        # Connections are not kept between calls: they break while Lambda is frozen.
        request = HTTPXRequest(
            connect_timeout=10, read_timeout=15,
            httpx_kwargs={"limits": httpx.Limits(max_keepalive_connections=0)},
        )
        application = ApplicationBuilder().token(Config.TELEGRAM_TOKEN).request(request).updater(None).build()
        register_handlers(application)
        await application.initialize()
        _application = application
    return _application


async def _process(payload: dict[str, Any]) -> None:
    application = await _get_application()
    # A pool per call, for the same reason. Opening it also wakes the database up.
    try:
        await pool.open_pool(Config.db_conninfo(), max_size=2, timeout=DATABASE_TIMEOUT_SECONDS)
    except Exception as e:
        logger.error("The database is not available: %s", type(e).__name__)
        raise DatabaseUnavailableError(type(e).__name__) from None
    try:
        await application.process_update(Update.de_json(payload, application.bot))
    finally:
        await pool.close_pool()


async def _manage(event: dict[str, Any]) -> dict[str, Any]:
    bot = (await _get_application()).bot
    task = event.get("task")
    if task == "set_webhook":
        # Updates that came while the bot was off are kept.
        await bot.set_webhook(
            event["url"], secret_token=webhook_secret(Config.TELEGRAM_TOKEN),
            allowed_updates=ALLOWED_UPDATES, drop_pending_updates=False, max_connections=MAX_CONNECTIONS,
        )
    elif task == "delete_webhook":
        await bot.delete_webhook(drop_pending_updates=False)
    elif task != "webhook_info":
        raise ValueError(f"Unknown task: {task}")
    info = await bot.get_webhook_info()
    return {
        "url": info.url,
        "pending_updates": info.pending_update_count,
        "last_error": info.last_error_message,
        "last_error_date": info.last_error_date.isoformat() if info.last_error_date else None,
    }
