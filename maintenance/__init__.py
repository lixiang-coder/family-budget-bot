"""The care of the bot's data in PostgreSQL: the nightly copy, restoring it, migrations as a deploy step.

Only the bot's own tables are touched. The statement tables raw_* in the same database belong to ingestion/.
"""
BOT_SCHEMAS: tuple[str, ...] = ("app", "budget")
VERSION_TABLE = "public.alembic_version"
LEDGER = "budget.transactions"
