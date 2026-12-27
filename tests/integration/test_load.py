"""The loader Lambda: an S3 event for an anonymized copy -> rows in PostgreSQL, against a fake S3."""

import io
import json
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

import boto3
import psycopg
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from moto import mock_aws
from sqlalchemy.engine import URL

from ingestion import handler as copy_handler
from ingestion import load
from tests.integration.conftest import connect

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "statements"
BUCKET = "test-landing"
BIT_COPY = "anonymized/source=bit/bit_transactions_2026.parquet"
STATEMENTS = [
    ("isracard", "1111_08_2026_with_undated_row.xlsx", "Анна_08_2026_with_undated_row"),
    ("leumi", "FibiSave0000_06.xls", "FibiSave0000_06"),
    ("bit", "bit_transactions_2026.csv", "bit_transactions_2026"),
]


@pytest.fixture
def s3(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-central-1")
    monkeypatch.setenv("CARD_OWNERS", json.dumps({"Анна": ["1111"]}))
    copy_handler.get_client.cache_clear()
    load.get_client.cache_clear()
    with mock_aws():
        client = boto3.client("s3", region_name="eu-central-1")
        client.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "eu-central-1"})
        yield client
    copy_handler.get_client.cache_clear()
    load.get_client.cache_clear()


@pytest.fixture
def conn(create_database: Callable[[], URL], monkeypatch: pytest.MonkeyPatch) -> Iterator[psycopg.Connection]:
    """An empty database, which the loader finds through its setting."""
    url = create_database()
    monkeypatch.setenv("NEON_DATABASE_URL", url.set(drivername="postgresql").render_as_string(hide_password=False))
    with connect(url) as connection:
        connection.autocommit = True
        yield connection


def _event(key: str) -> dict[str, Any]:
    return {"Records": [{"s3": {"bucket": {"name": BUCKET}, "object": {"key": quote_plus(key, safe="/")}}}]}


def _load_statement(client: Any, source: str, file_name: str, data: bytes) -> None:
    """Both functions in a row, as in AWS."""
    raw_key = f"source={source}/{file_name}"
    client.put_object(Bucket=BUCKET, Key=raw_key, Body=data)
    copy_handler.handler(_event(raw_key), None)
    [copy] = client.list_objects_v2(Bucket=BUCKET, Prefix=f"anonymized/source={source}/")["Contents"]
    load.handler(_event(copy["Key"]), None)


def _load_bit(client: Any, *amounts: str) -> None:
    lines = "".join(f"01.06.26,Done,secret,{amount}\n" for amount in amounts)
    _load_statement(client, "bit", "bit_transactions_2026.csv", f"Date,Status,Description,Amount\n{lines}".encode())


def _amounts(conn: psycopg.Connection) -> list[Decimal]:
    return [amount for (amount,) in conn.execute("SELECT amount FROM raw_bit ORDER BY row_number")]


@pytest.mark.parametrize(("source", "file_name", "name"), STATEMENTS)
def test_every_row_and_value_of_the_copy_is_loaded(
    s3: Any, conn: psycopg.Connection, source: str, file_name: str, name: str
) -> None:
    _load_statement(s3, source, file_name, (FIXTURES / source / file_name).read_bytes())

    body = s3.get_object(Bucket=BUCKET, Key=f"anonymized/source={source}/{name}.parquet")["Body"].read()
    expected = pq.read_table(io.BytesIO(body))
    if source != "isracard":
        assert expected["card_owner"].null_count == expected.num_rows
        expected = expected.drop_columns("card_owner")
    columns = ", ".join(expected.column_names)
    loaded = conn.execute(f"SELECT {columns} FROM raw_{source} ORDER BY row_number").fetchall()
    assert loaded == [tuple(row.values()) for row in expected.to_pylist()]
    assert {file for (file,) in conn.execute(f"SELECT file_name FROM raw_{source}")} == {name}
    assert conn.execute(f"SELECT count(*) FROM raw_{source} WHERE ingested_at IS NULL").fetchone() == (0,)


def test_a_replaced_file_replaces_only_its_own_rows(s3: Any, conn: psycopg.Connection) -> None:
    _load_bit(s3, "1", "2", "3")
    conn.execute(
        "INSERT INTO raw_bit SELECT 'other', row_number, date, status, description, amount, fee, payment_method,"
        " direction, counterparty, statement_period_start, statement_period_end, parser_version FROM raw_bit"
    )
    _load_bit(s3, "4.35", "5")
    counts = dict(conn.execute("SELECT file_name, count(*) FROM raw_bit GROUP BY file_name").fetchall())
    assert counts == {"bit_transactions_2026": 2, "other": 3}


def test_the_same_event_twice_gives_no_duplicates(s3: Any, conn: psycopg.Connection) -> None:
    _load_bit(s3, "4.35", "5")
    load.handler(_event(BIT_COPY), None)
    assert _amounts(conn) == [Decimal("4.35"), Decimal("5")]


def test_overlapping_first_runs_all_succeed(s3: Any, conn: psycopg.Connection) -> None:
    """Also while the tables do not exist yet."""
    s3.put_object(Bucket=BUCKET, Key="source=bit/bit_transactions_2026.csv", Body=b"Date,Status,Amount\n01.06.26,Done,5\n")
    copy_handler.handler(_event("source=bit/bit_transactions_2026.csv"), None)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: load.handler(_event(BIT_COPY), None), range(16)))
    assert _amounts(conn) == [Decimal("5")]


def test_a_failed_load_keeps_the_previous_rows_and_quotes_nothing(
    s3: Any, conn: psycopg.Connection, caplog: pytest.LogCaptureFixture
) -> None:
    _load_bit(s3, "5")
    body = s3.get_object(Bucket=BUCKET, Key=BIT_COPY)["Body"].read()
    rows = pq.read_table(io.BytesIO(body))
    buffer = io.BytesIO()
    pq.write_table(pa.concat_tables([rows, rows]), buffer)  # breaks the primary key after the delete
    s3.put_object(Bucket=BUCKET, Key=BIT_COPY, Body=buffer.getvalue())

    with pytest.raises(load.LoadError) as error:
        load.handler(_event(BIT_COPY), None)
    assert str(error.value) == "UniqueViolation 23505"
    assert error.value.__suppress_context__
    assert "secret" not in caplog.text
    assert _amounts(conn) == [Decimal("5")]


def test_connection_details_stay_out_of_the_error(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setenv("NEON_DATABASE_URL", "postgresql://someone:hidden@localhost:1/budget")
    with pytest.raises(load.LoadError) as error:
        load.handler(_event(BIT_COPY), None)
    assert str(error.value) == "OperationalError"
    assert "someone" not in caplog.text and "hidden" not in caplog.text


def test_other_objects_are_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NEON_DATABASE_URL", raising=False)
    load.handler(_event("source=bit/bit_transactions_2026.csv"), None)
