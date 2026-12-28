"""Runs the bot's Lambda handler against a fake Telegram. A module of its own, so that a test can
start it in several processes at once, as AWS does with simultaneous updates."""
import json
import os
from typing import Any
from unittest.mock import patch

TOKEN = "123456:test-token"
BOT = {"id": 123456, "is_bot": True, "first_name": "Budget", "username": "budget_test_bot"}


class FakeTelegram:
    """Answers the Bot API calls and keeps them: (method, parameters)."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.file = b""
        self.webhook_url = ""

    def sent(self, method: str = "sendMessage") -> list[dict[str, Any]]:
        return [parameters for name, parameters in self.calls if name == method]

    async def do_request(self, url: str, method: str, request_data: Any = None, **_: Any) -> tuple[int, bytes]:
        if "/file/" in url:
            return 200, self.file
        name = url.rsplit("/", 1)[-1]
        parameters = dict(request_data.parameters) if request_data else {}
        self.calls.append((name, parameters))
        if name == "setWebhook":
            self.webhook_url = parameters["url"]
        elif name == "deleteWebhook":
            self.webhook_url = ""
        result: Any = True
        if name == "getMe":
            result = BOT
        elif name == "getFile":
            result = {"file_id": "file_1", "file_unique_id": "u1", "file_path": "documents/file_1"}
        elif name == "getWebhookInfo":
            result = {"url": self.webhook_url, "has_custom_certificate": False, "pending_update_count": 3}
        elif name in ("sendMessage", "editMessageText"):
            result = {"message_id": 900, "date": 0, "chat": {"id": 1001, "type": "private"}, "text": "ok"}
        return 200, json.dumps({"ok": True, "result": result}).encode()


def request(update: dict[str, Any], secret: str | None = None) -> dict[str, Any]:
    """The event that a function URL passes to Lambda."""
    from bot.webhook import SECRET_HEADER, webhook_secret

    return {
        "requestContext": {"http": {"method": "POST"}},
        "headers": {SECRET_HEADER: webhook_secret(TOKEN) if secret is None else secret},
        "body": json.dumps(update),
        "isBase64Encoded": False,
    }


def deliver(conninfo: str, user_id: int, update: dict[str, Any]) -> int:
    """One Lambda process that gets one update. Returns the number of replies."""
    os.environ["TELEGRAM_TOKEN"] = TOKEN
    from telegram.request import HTTPXRequest

    from bot import webhook
    from bot.config import Config

    telegram = FakeTelegram()
    Config.TELEGRAM_TOKEN, Config.ALLOWED_USER_IDS = TOKEN, [user_id]
    Config.NEON_DATABASE_URL = conninfo
    with patch.object(webhook, "load_settings"), patch.object(HTTPXRequest, "do_request", telegram.do_request):
        assert webhook.handler(request(update), None)["statusCode"] == 200
    return len(telegram.sent())
