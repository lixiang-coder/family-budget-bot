"""Runs the bot by polling, for a local start. In AWS a webhook wakes it up: bot/webhook.py."""
import logging

from telegram.ext import Application, ApplicationBuilder

from bot.application import ALLOWED_UPDATES, register_handlers
from bot.config import Config
from bot.db_migrate import run_migrations
from db import pool

# Configure logging to output to console
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)

logger = logging.getLogger(__name__)


class WebhookIsSetError(RuntimeError):
    """This token already works through the webhook."""


async def _prepare(application: Application) -> None:
    # Polling starts by deleting the webhook, which would silently switch off the bot in AWS.
    if (await application.bot.get_webhook_info()).url:
        raise WebhookIsSetError("The bot with this token runs in AWS (its webhook is set). Use a test bot's token.")
    await pool.open_pool(Config.db_conninfo())


async def _close_db_pool(application: Application) -> None:
    await pool.close_pool()


def main() -> None:
    """Main entry point for the bot application."""
    if not Config.TELEGRAM_TOKEN:
        logger.error("TELEGRAM_TOKEN is not set in .env!")
        return

    if not Config.ALLOWED_USER_IDS:
        logger.warning("ALLOWED_USER_IDS is empty! No one will be able to use the bot.")

    # Bring the database schema up to date (Alembic). Fails loudly instead of starting on a bad schema.
    logger.info("Running database migrations...")
    run_migrations()

    # One connection pool for the whole process, opened inside the bot's event loop.
    application = (
        ApplicationBuilder()
        .token(Config.TELEGRAM_TOKEN)
        .post_init(_prepare)
        .post_shutdown(_close_db_pool)
        .build()
    )
    register_handlers(application)

    logger.info("Starting bot polling...")
    application.run_polling(allowed_updates=ALLOWED_UPDATES)
