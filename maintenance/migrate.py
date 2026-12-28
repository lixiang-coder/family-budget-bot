"""Lambda entry point: brings the schema of the bot's data up to date. The deploy calls it before it
updates the bot (.github/scripts/deploy_bot.sh).

Until the bot's data is moved to this database there is nothing to migrate, and nothing is created.
"""
import logging
from typing import Any

from bot.db_migrate import run_migrations

for _name in ("bot", "alembic.runtime.migration"):
    logging.getLogger(_name).setLevel(logging.INFO)

logger = logging.getLogger(__name__)


class MigrationError(RuntimeError):
    """The schema is unchanged. The original message is left out: it names the host and the user."""


def handler(event: dict[str, Any], context: Any) -> dict[str, bool]:
    try:
        return {"migrated": run_migrations(create=False, max_retries=3)}
    except Exception as e:
        cause = getattr(e, "orig", None) or e  # SQLAlchemy wraps the driver's error
        diag = getattr(cause, "diag", None)
        logger.error("Not migrated: %s", (diag and diag.message_primary) or type(cause).__name__)
        raise MigrationError(type(cause).__name__) from None
