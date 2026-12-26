"""Statement files go to S3 unchanged, one object per file name."""

from pathlib import Path
from unittest.mock import MagicMock

import boto3
import pytest

from storage import s3


def test_key_is_the_bank_and_the_file_name() -> None:
    assert s3.build_s3_key("leumi", "FibiSave_2026_12.xls") == "source=leumi/FibiSave_2026_12.xls"


def test_upload_sends_the_file_with_its_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    client = MagicMock()
    monkeypatch.setattr(boto3, "client", MagicMock(return_value=client))

    s3.upload_file_to_s3(Path("bit.csv"), "bucket", "source=bit/bit.csv", {"origin": "folder"})

    client.upload_file.assert_called_once_with(
        "bit.csv", "bucket", "source=bit/bit.csv", ExtraArgs={"Metadata": {"origin": "folder"}}
    )


def test_a_failed_upload_is_not_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    client = MagicMock()
    client.upload_file.side_effect = boto3.exceptions.S3UploadFailedError("denied")
    monkeypatch.setattr(boto3, "client", MagicMock(return_value=client))

    with pytest.raises(boto3.exceptions.S3UploadFailedError):
        s3.upload_file_to_s3(Path("bit.csv"), "bucket", "source=bit/bit.csv", {})
