"""The bot's Lambda entry point against a real database and a fake Telegram (#111)."""
import multiprocessing
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timezone
from typing import Any

import boto3
import psycopg
import pytest
from moto import mock_aws
from sqlalchemy.engine import URL
from telegram.request import HTTPXRequest

from bot import webhook
from bot.config import Config
from bot.services.backup import BackupResult
from db import pool
from tests.integration.conftest import Household, connect
from tests.integration.lambda_bot import BOT, TOKEN, FakeTelegram, deliver, request

BUCKET = "test-landing"
LATE_EVENING = datetime(2026, 6, 1, 22, 30, tzinfo=timezone.utc)  # already 2 June in Israel


@pytest.fixture
def telegram(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeTelegram]:
    fake = FakeTelegram()
    monkeypatch.setattr(HTTPXRequest, "do_request", fake.do_request)
    monkeypatch.setattr(webhook, "_application", None)
    monkeypatch.setattr(webhook, "load_settings", lambda: None)
    monkeypatch.setattr(Config, "TELEGRAM_TOKEN", TOKEN)
    monkeypatch.setattr(Config, "ALLOWED_USER_IDS", [1001])
    monkeypatch.setattr(Config, "BOT_TIMEZONE", "Asia/Jerusalem")
    yield fake


@pytest.fixture
def conninfo(seeded_url: URL, household: Household, monkeypatch: pytest.MonkeyPatch) -> str:
    text = seeded_url.set(drivername="postgresql").render_as_string(hide_password=False)
    monkeypatch.setattr(Config, "NEON_DATABASE_URL", text)
    return text


def _user(user_id: int = 1001) -> dict[str, Any]:
    return {"id": user_id, "is_bot": False, "first_name": "Test", "language_code": "en"}


def _message(user_id: int = 1001, **content: Any) -> dict[str, Any]:
    return {
        "message_id": 10, "date": int(LATE_EVENING.timestamp()), "chat": {"id": user_id, "type": "private"},
        "from": _user(user_id), **content,
    }


def _text(update_id: int, text: str, user_id: int = 1001) -> dict[str, Any]:
    return {"update_id": update_id, "message": _message(user_id, text=text)}


def _press(update_id: int, data: str, question: dict[str, Any]) -> dict[str, Any]:
    query = {"id": "1", "from": _user(), "chat_instance": "1", "data": data, "message": question}
    return {"update_id": update_id, "callback_query": query}


def _entries(url: URL) -> list[tuple[Any, ...]]:
    with connect(url) as conn:
        return conn.execute("SELECT description, amount, date::date FROM budget.transactions ORDER BY id").fetchall()


# The tests are synchronous, as Lambda calls the handler: it runs its own event loop.

def test_an_expense_is_saved_with_the_day_it_was_sent(telegram: FakeTelegram, conninfo: str, seeded_url: URL) -> None:
    assert webhook.handler(request(_text(1, "testcoffee testcash 25, taxi testcash 40 yesterday")), None) == {
        "statusCode": 200
    }
    assert _entries(seeded_url) == [("testcoffee", -25, date(2026, 6, 2)), ("taxi", -40, date(2026, 6, 1))]
    [reply] = telegram.sent()
    assert "testcoffee" in reply["text"]


def test_a_repeated_update_saves_and_answers_nothing(telegram: FakeTelegram, conninfo: str, seeded_url: URL) -> None:
    update = _text(1, "testcoffee testcash 25")
    for _ in range(3):
        assert webhook.handler(request(update), None)["statusCode"] == 200
    assert len(_entries(seeded_url)) == 1
    assert len(telegram.sent()) == 1

    # The same text in a new message is a new expense.
    webhook.handler(request(_text(2, "testcoffee testcash 25")), None)
    assert len(_entries(seeded_url)) == 2


def test_copies_that_arrive_at_once_save_one_expense(conninfo: str, seeded_url: URL) -> None:
    update = _text(1, "testcoffee testcash 25")
    with ProcessPoolExecutor(6, mp_context=multiprocessing.get_context("spawn")) as processes:
        runs = [processes.submit(deliver, conninfo, 1001, update) for _ in range(12)]
        assert sum(run.result() for run in runs) == 1
    assert len(_entries(seeded_url)) == 1


def test_a_failed_copy_does_not_block_the_next_one(
    telegram: FakeTelegram, conninfo: str, seeded_url: URL, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*_: Any, **__: Any) -> None:
        raise RuntimeError("failed after the claim")

    update = _text(1, "testcoffee testcash 25")
    with monkeypatch.context() as patched:
        patched.setattr("bot.handlers.expense.save_expense_item", broken)
        webhook.handler(request(update), None)
    assert _entries(seeded_url) == []
    assert telegram.sent()[-1]["text"].startswith("❌")

    webhook.handler(request(update), None)
    assert len(_entries(seeded_url)) == 1


def test_an_old_claim_does_not_swallow_a_new_update_with_the_same_number(
    telegram: FakeTelegram, conninfo: str, seeded_url: URL
) -> None:
    webhook.handler(request(_text(1, "testcoffee testcash 25")), None)
    with connect(seeded_url) as conn:
        conn.execute("UPDATE app.telegram_updates SET received_at = now() - interval '8 days'")
    webhook.handler(request(_text(1, "taxi testcash 40")), None)
    webhook.handler(request(_text(1, "taxi testcash 40")), None)
    assert [name for name, *_ in _entries(seeded_url)] == ["testcoffee", "taxi"]


@pytest.mark.parametrize("secret", ["", "wrong", "неверный"])
def test_other_callers_are_rejected_before_anything_happens(
    telegram: FakeTelegram, monkeypatch: pytest.MonkeyPatch, secret: str
) -> None:
    monkeypatch.setattr(Config, "NEON_DATABASE_URL", "postgresql://nobody@localhost:1/none")
    assert webhook.handler(request(_text(1, "testcoffee testcash 25"), secret), None) == {"statusCode": 403}
    without_header = request(_text(1, "x")) | {"headers": {}}
    assert webhook.handler(without_header, None) == {"statusCode": 403}
    assert telegram.calls == []


def test_a_stranger_gets_nothing_but_a_refusal(telegram: FakeTelegram, conninfo: str, seeded_url: URL) -> None:
    webhook.handler(request(_text(1, "testcoffee testcash 25", user_id=666)), None)
    assert _entries(seeded_url) == []
    assert [m["text"] for m in telegram.sent()] == ["Sorry, this bot is private."]


def test_connections_that_died_between_calls_do_not_matter(
    telegram: FakeTelegram, conninfo: str, seeded_url: URL
) -> None:
    webhook.handler(request(_text(1, "testcoffee testcash 25")), None)
    with connect(seeded_url) as conn:
        left = conn.execute(
            "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
            "AND pid <> pg_backend_pid() AND application_name = '' AND query LIKE '%telegram_updates%'"
        ).fetchone()
        assert left == (0,)  # nothing stays open, so Neon can sleep
        _drop_connections(conn)
    webhook.handler(request(_text(2, "taxi testcash 40")), None)
    assert len(_entries(seeded_url)) == 2


async def test_polling_replaces_a_dead_connection(conninfo: str, seeded_url: URL) -> None:
    await pool.open_pool(conninfo, min_size=1, max_size=1)
    try:
        for _ in range(2):
            async with pool.connection() as conn:
                await conn.execute("SELECT 1 FROM transactions")
            with connect(seeded_url) as other:
                _drop_connections(other)
    finally:
        await pool.close_pool()


def _drop_connections(conn: psycopg.Connection) -> None:
    """What Neon does when it goes to sleep."""
    conn.execute(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        "WHERE datname = current_database() AND pid <> pg_backend_pid()"
    )


def test_without_the_database_telegram_has_to_send_the_update_again(
    telegram: FakeTelegram, conninfo: str, seeded_url: URL, monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    update = _text(1, "testcoffee testcash 25")
    with monkeypatch.context() as patched:
        patched.setattr(Config, "NEON_DATABASE_URL", "postgresql://someone:hidden@localhost:1/budget")
        patched.setattr(webhook, "DATABASE_TIMEOUT_SECONDS", 0.5)
        with pytest.raises(webhook.DatabaseUnavailableError) as error:
            webhook.handler(request(update), None)
    assert "hidden" not in str(error.value) + caplog.text
    assert telegram.sent() == []

    webhook.handler(request(update), None)
    assert len(_entries(seeded_url)) == 1


def test_a_broken_body_is_refused(telegram: FakeTelegram) -> None:
    assert webhook.handler(request({}) | {"body": "{"}, None) == {"statusCode": 400}


def test_a_statement_goes_from_the_chat_to_s3(
    telegram: FakeTelegram, conninfo: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-central-1")
    monkeypatch.setattr(Config, "LANDING_BUCKET", BUCKET)
    telegram.file = b"statement bytes"
    file_message = _message(document={"file_id": "file_1", "file_unique_id": "u1", "file_name": "FibiSave77.xls"})
    with mock_aws():
        client = boto3.client("s3", region_name="eu-central-1")
        client.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "eu-central-1"})

        webhook.handler(request({"update_id": 1, "message": file_message}), None)
        [question] = telegram.sent()
        assert question["reply_parameters"]["message_id"] == 10  # a reply to the file
        button = question["reply_markup"]["inline_keyboard"][-1][-1]
        assert button["callback_data"] == "stmt:leumi:2026_06"

        asked = {"message_id": 900, "date": 1, "chat": {"id": 1001, "type": "private"}, "from": BOT,
                 "text": "?", "reply_to_message": file_message}
        webhook.handler(request(_press(2, button["callback_data"], asked)), None)

        [stored] = client.list_objects_v2(Bucket=BUCKET)["Contents"]
        assert stored["Key"] == "source=leumi/FibiSave_2026_06.xls"
        assert client.get_object(Bucket=BUCKET, Key=stored["Key"])["Body"].read() == b"statement bytes"
    assert "FibiSave_2026_06.xls" in telegram.sent("editMessageText")[-1]["text"]


def test_a_repeated_backup_command_makes_one_copy(
    telegram: FakeTelegram, conninfo: str, seeded_url: URL, monkeypatch: pytest.MonkeyPatch
) -> None:
    copies: list[int] = []
    monkeypatch.setattr("bot.handlers.admin.make_backup", lambda: copies.append(1) or BackupResult.DONE)
    command = _text(1, "/backup")
    command["message"]["entities"] = [{"type": "bot_command", "offset": 0, "length": 7}]

    for is_admin, update_id in ((False, 1), (True, 2), (True, 2)):
        with connect(seeded_url) as conn:
            conn.execute("UPDATE budget.users SET is_admin = %s WHERE id = 1001", (is_admin,))
        webhook.handler(request(command | {"update_id": update_id}), None)
        assert len(copies) == is_admin
    assert len(telegram.sent()) == 2  # the refusal and the result


def test_the_webhook_is_managed_by_a_direct_call(telegram: FakeTelegram) -> None:
    url = "https://example.lambda-url.eu-central-1.on.aws/"
    assert webhook.handler({"task": "set_webhook", "url": url}, None)["url"] == url
    [call] = telegram.sent("setWebhook")
    assert call["secret_token"] == webhook.webhook_secret(TOKEN)
    assert call["allowed_updates"] == ["message", "callback_query"]
    assert not call.get("drop_pending_updates")

    assert webhook.handler({"task": "webhook_info"}, None)["pending_updates"] == 3
    assert webhook.handler({"task": "delete_webhook"}, None)["url"] == ""
    with pytest.raises(ValueError):
        webhook.handler({"task": "something"}, None)
