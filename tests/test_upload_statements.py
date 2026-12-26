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

    assert script.upload_statements(tmp_path, "bucket") == 3

    assert [call.args for call in upload.call_args_list] == [
        (tmp_path / "Binleumi/leumi_12.xls", "bucket", "source=leumi/leumi_12.xls", {}),
        (tmp_path / "Bit/bit_12.CSV", "bucket", "source=bit/bit_12.CSV", {}),
        (tmp_path / "IsraCard/card/card_12.xlsx", "bucket", "source=isracard/card_12.xlsx", {}),
    ]
