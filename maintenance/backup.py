"""Lambda entry point: the nightly copy of the bot's data in S3.

Two objects are written over and over, the bucket's versioning and lifecycle rules (terraform/) keep the
older copies: 3 daily and 2 weekly. scripts/restore_db.py loads a copy back. Any error is raised, so Lambda
counts the run as failed and an alarm sends an email.
"""
import gzip
import logging
import os
import subprocess
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import boto3
import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from bot.config import Config
from maintenance import BOT_SCHEMAS, VERSION_TABLE, dump

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

DAILY_KEY = "backups/bot_daily.sql.gz"
WEEKLY_KEY = "backups/bot_weekly.sql.gz"
WEEKLY_DAY = 6  # Sunday
CONNECT_TIMEOUT_SECONDS = 30  # Neon needs a moment to wake up


class BackupError(RuntimeError):
    """No copy was written, the previous ones are untouched."""


@lru_cache(maxsize=1)
def get_client() -> Any:
    return boto3.client("s3")


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    text = create_dump(Config.direct_db_conninfo())
    # A broken or empty copy must not push out a good one.
    rows = dump.parse(text).row_counts
    body = gzip.compress(text.encode())
    keys = [DAILY_KEY]
    if datetime.now(timezone.utc).weekday() == WEEKLY_DAY:
        keys.append(WEEKLY_KEY)
    for key in keys:
        get_client().put_object(Bucket=Config.LANDING_BUCKET, Key=key, Body=body)
        logger.info("Wrote %s: %d rows, %d bytes", key, sum(rows.values()), len(body))
    return {"keys": keys, "rows": sum(rows.values())}


def create_dump(conninfo: str) -> str:
    """The bot's schemas and the migration version, as one plain-text script."""
    conninfo = make_conninfo(conninfo, connect_timeout=CONNECT_TIMEOUT_SECONDS)
    try:
        with psycopg.connect(conninfo) as conn:
            conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
            # pg_dump cannot take whole schemas and a single table in one run. Two runs see the same data.
            snapshot = conn.execute("SELECT pg_export_snapshot()").fetchone()[0]
            schemas = [f"--schema={name}" for name in BOT_SCHEMAS]
            return _pg_dump(conninfo, snapshot, *schemas) + _pg_dump(conninfo, snapshot, f"--table={VERSION_TABLE}")
    except psycopg.Error as e:
        raise BackupError(f"{type(e).__name__} {e.sqlstate or ''}".strip()) from None


def _pg_dump(conninfo: str, snapshot: str, *what: str) -> str:
    parts = conninfo_to_dict(conninfo)
    password = str(parts.pop("password", ""))
    result = subprocess.run(
        [_pg_dump_path(), "--no-owner", "--no-privileges", f"--snapshot={snapshot}", *what,
         f"--dbname={make_conninfo(**parts)}"],
        env=_environment() | {"PGPASSWORD": password}, capture_output=True, text=True, encoding="utf-8",
    )
    if result.returncode:
        message = result.stderr.strip()
        for name in ("host", "hostaddr", "user", "dbname"):
            if value := parts.get(name):
                message = message.replace(str(value), f"<{name}>")
        raise BackupError(f"pg_dump failed: {message}")
    return result.stdout


def _pg_dump_path() -> str:
    """maintenance/build_lambda.sh puts pg_dump into the package; elsewhere PG_DUMP or the installed one is used."""
    packaged = _packaged_folder() / "pg_dump"
    return str(packaged) if packaged.exists() else os.environ.get("PG_DUMP", "pg_dump")


def _environment() -> dict[str, str]:
    """pg_dump gets no AWS keys, and finds the libraries it was packaged with."""
    kept = {name: os.environ[name] for name in ("PATH", "HOME") if name in os.environ}
    if (folder := _packaged_folder()).exists():
        kept["LD_LIBRARY_PATH"] = str(folder / "lib")
    return kept


def _packaged_folder() -> Path:
    return Path(__file__).resolve().parent.parent / "pg"
