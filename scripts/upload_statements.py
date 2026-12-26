"""Uploads every bank statement from the bank folder to S3."""

import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path.cwd()))  # the repo root

from storage.s3 import build_s3_key, upload_file_to_s3  # noqa: E402

logger = logging.getLogger(__name__)

BANK_FOLDER = Path(__file__).resolve().parent.parent / "bank"
SOURCES = {"Binleumi": "leumi", "Bit": "bit", "IsraCard": "isracard"}
EXTENSIONS = {".xls", ".xlsx", ".csv"}


def upload_statements(folder: Path, bucket: str) -> int:
    count = 0
    for subfolder, source in SOURCES.items():
        for path in sorted((folder / subfolder).rglob("*")):
            if path.suffix.lower() in EXTENSIONS:
                upload_file_to_s3(path, bucket, build_s3_key(source, path.name), {})
                count += 1
    return count


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    load_dotenv()
    uploaded = upload_statements(BANK_FOLDER, os.environ["AWS_S3_LANDING_BUCKET_NAME"])
    logger.info(f"Uploaded {uploaded} statements")
