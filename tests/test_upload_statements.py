"""The upload script picks the statements from the bank folder and names their bank."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from scripts import upload_statements as script


def test_sends_statements_from_every_bank_and_skips_other_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = [
        "Binleumi/leumi_12.xls",
        "Binleumi/leumi_12.pdf",
        "Bit/bit_12.CSV",
        "IsraCard/card/card_12.xlsx",
        "Other/other.xls",
    ]
    for name in files:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    upload = MagicMock()
    monkeypatch.setattr(script, "upload_file_to_s3", upload)

    assert script.upload_statements(tmp_path, "bucket", tmp_path / "new" / "state.json") == 3

    assert [call.args for call in upload.call_args_list] == [
        (tmp_path / "Binleumi/leumi_12.xls", "bucket", "source=leumi/leumi_12.xls", {}),
        (tmp_path / "Bit/bit_12.CSV", "bucket", "source=bit/bit_12.CSV", {}),
        (tmp_path / "IsraCard/card/card_12.xlsx", "bucket", "source=isracard/card_12.xlsx", {}),
    ]


def test_sends_only_new_and_changed_statements(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "Bit").mkdir()
    november, december = tmp_path / "Bit/bit_11.csv", tmp_path / "Bit/bit_12.csv"
    november.write_text("old")
    december.write_text("half of the month")
    state = tmp_path / "state.json"
    upload = MagicMock()
    monkeypatch.setattr(script, "upload_file_to_s3", upload)

    assert script.upload_statements(tmp_path, "bucket", state) == 2
    assert script.upload_statements(tmp_path, "bucket", state) == 0

    december.write_text("the whole month")
    upload.reset_mock()
    assert script.upload_statements(tmp_path, "bucket", state) == 1
    assert upload.call_args.args[0] == december


def test_a_failed_statement_is_sent_again_next_time(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "Bit").mkdir()
    for name in ("bit_11.csv", "bit_12.csv"):
        (tmp_path / "Bit" / name).write_text(name)
    state = tmp_path / "state.json"
    monkeypatch.setattr(script, "upload_file_to_s3", MagicMock(side_effect=[None, OSError("offline")]))
    with pytest.raises(OSError):
        script.upload_statements(tmp_path, "bucket", state)

    upload = MagicMock()
    monkeypatch.setattr(script, "upload_file_to_s3", upload)
    assert script.upload_statements(tmp_path, "bucket", state) == 1
    assert upload.call_args.args[0].name == "bit_12.csv"


def test_a_wrong_folder_is_not_taken_for_an_empty_one(tmp_path: Path) -> None:
    with pytest.raises(NotADirectoryError):
        script.upload_statements(tmp_path / "missing", "bucket", tmp_path / "state.json")
