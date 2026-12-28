"""Lambda entry point: tells the admin in Telegram that the nightly copy failed or was not made.

CloudWatch alarms call it (terraform/). It needs neither the database nor the bot's own function, so it
works when they do not.
"""
import json
import logging
import urllib.error
import urllib.request
from typing import Any

from bot.parameters import read_parameters
from bot.texts import get_text

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

MISSING_ALARM = "backup-bot-missing"  # a part of the alarm's name in terraform/locals.tf
LANGUAGE = "ru"  # an alarm does not say who reads it
TIMEOUT_SECONDS = 10


class AlertError(RuntimeError):
    """The message was not sent. Lambda tries twice more."""


def handler(event: dict[str, Any], context: Any) -> dict[str, bool]:
    alarm = event["alarmData"]
    is_missing = MISSING_ALARM in alarm["alarmName"]
    # A new alarm finds no copy because there was none yet: only a copy that stops coming is news.
    if is_missing and alarm.get("previousState", {}).get("value") == "INSUFFICIENT_DATA":
        logger.info("%s has just been created, no message", alarm["alarmName"])
        return {"sent": False}
    token, user_ids = read_parameters()
    _send(token, user_ids[0], get_text("backup_alert_missing" if is_missing else "backup_alert_failed", LANGUAGE))
    logger.info("Sent a message about %s", alarm["alarmName"])
    return {"sent": True}


def _send(token: str, chat_id: int, text: str) -> None:
    try:
        request = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=json.dumps({"chat_id": chat_id, "text": text}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS):
            pass
    except Exception as e:  # the original message may quote the address, and the token is in it
        code = f" {e.code}" if isinstance(e, urllib.error.HTTPError) else ""
        raise AlertError(f"{type(e).__name__}{code}") from None
