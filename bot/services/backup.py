"""A copy of the bot's data on request. The function of the nightly copy makes it (maintenance/backup.py)."""
import json
import logging
from enum import Enum

import boto3
from botocore.config import Config as ClientConfig
from botocore.exceptions import ReadTimeoutError

from bot.config import Config

logger = logging.getLogger(__name__)

# The bot's own call must end within its 60 seconds. A copy usually takes a few.
WAIT_SECONDS = 30


class BackupResult(Enum):
    """The values are keys of bot/texts.py."""

    DONE = "backup_done"
    FAILED = "backup_failed"
    UNKNOWN = "backup_unknown"  # no answer in time, the copy may still be made
    NOT_AVAILABLE = "backup_not_available"


def make_backup() -> BackupResult:
    """Start the function once and wait for its answer."""
    if not Config.BACKUP_FUNCTION:
        return BackupResult.NOT_AVAILABLE
    # Without a second attempt: it would start a second copy.
    config = ClientConfig(connect_timeout=5, read_timeout=WAIT_SECONDS, retries={"total_max_attempts": 1})
    try:
        answer = boto3.client("lambda", config=config).invoke(
            FunctionName=Config.BACKUP_FUNCTION, Payload=json.dumps({"manual": True})
        )
        if "FunctionError" not in answer and json.load(answer["Payload"])["ok"]:
            return BackupResult.DONE
    except ReadTimeoutError:
        return BackupResult.UNKNOWN
    except Exception:
        logger.exception("The backup function was not called")
    return BackupResult.FAILED
