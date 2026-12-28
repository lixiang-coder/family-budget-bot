"""Tests for .github/scripts/deploy_bot.sh with a fake `aws` that writes its calls to a file."""
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "deploy_bot.sh"
FAKE_AWS = """#!/usr/bin/env bash
echo "$*" >> "$CALLS"
if [[ -n "${FAIL_ON:-}" && "$*" == *"$FAIL_ON"* ]]; then
  echo "An error occurred ($FAIL_WITH) when calling the operation: details" >&2
  exit 254
fi
case "$1 $2" in
  "s3api put-object") echo version-1 ;;
  "lambda invoke") echo "${FUNCTION_ERROR:-None}" ;;
  "lambda wait") ;;
  *) echo answer ;;
esac
"""
SECRETS = {"TELEGRAM_TOKEN": "123:secret", "ALLOWED_USER_IDS": "1001,1002"}


def _deploy(tmp_path: Path, **env: str) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    aws = tmp_path / "bin" / "aws"
    aws.parent.mkdir()
    aws.write_text(FAKE_AWS)
    aws.chmod(0o755)
    calls = tmp_path / "calls"
    calls.touch()
    settings = {
        "PATH": f"{aws.parent}:{os.environ['PATH']}", "CALLS": str(calls), "BUCKET": "bucket", "BOT_FUNCTION": "the-bot",
        "MIGRATE_FUNCTION": "the-migration", "BACKUP_FUNCTION": "the-backup", "ALERT_FUNCTION": "the-alert", "PARAMETERS_PREFIX": "/p", **SECRETS,
    }
    result = subprocess.run([str(SCRIPT)], env=settings | env, capture_output=True, text=True)
    return result, calls.read_text().splitlines()


def test_the_bot_is_updated_last_after_the_migrations(tmp_path: Path) -> None:
    result, calls = _deploy(tmp_path)
    assert result.returncode == 0, result.stderr
    steps = [
        "put-parameter --name /p/telegram-token", "put-parameter --name /p/allowed-user-ids",
        "update-function-code --function-name the-alert", "update-function-code --function-name the-backup", "update-function-code --function-name the-migration",
        "wait function-updated --function-name the-migration", "invoke --function-name the-migration",
        "update-function-code --function-name the-bot",
    ]
    places = [next(i for i, call in enumerate(calls) if step in call) for step in steps]
    assert places == sorted(places)


def test_nothing_secret_is_printed(tmp_path: Path) -> None:
    result, calls = _deploy(tmp_path)
    assert not any(value in result.stdout + result.stderr for value in SECRETS.values())
    for call in calls:  # only these two forms do not bring the function's settings back
        if call.startswith("lambda "):
            assert "--query Function" in call or call.startswith("lambda wait function-updated")


@pytest.mark.parametrize("error", ["ResourceNotFoundException", "AccessDeniedException"])
def test_before_terraform_apply_nothing_is_deployed_and_the_run_does_not_fail(tmp_path: Path, error: str) -> None:
    result, calls = _deploy(tmp_path, FAIL_ON="get-function-configuration", FAIL_WITH=error)
    assert result.returncode == 0
    assert "::warning::" in result.stdout
    assert len(calls) == 1


def test_another_error_of_the_check_fails_the_run(tmp_path: Path) -> None:
    result, calls = _deploy(tmp_path, FAIL_ON="get-function-configuration", FAIL_WITH="ExpiredTokenException")
    assert result.returncode == 1
    assert len(calls) == 1


@pytest.mark.parametrize("env", [
    {"FUNCTION_ERROR": "Unhandled"},
    {"FAIL_ON": "lambda invoke", "FAIL_WITH": "TooManyRequestsException"},
    {"FAIL_ON": "put-parameter", "FAIL_WITH": "AccessDeniedException"},
    {"FAIL_ON": "wait function-updated", "FAIL_WITH": "Waiter"},
    {"TELEGRAM_TOKEN": ""},
])
def test_after_a_failure_the_bot_keeps_its_old_code(tmp_path: Path, env: dict[str, str]) -> None:
    result, calls = _deploy(tmp_path, **env)
    assert result.returncode != 0
    assert not any("update-function-code --function-name the-bot" in call for call in calls)
