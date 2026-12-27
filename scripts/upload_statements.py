"""Uploads new and changed bank statements from the bank folder to S3."""

import hashlib
import json
import logging
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path.cwd()))  # the repo root

from storage.s3 import build_s3_key, upload_file_to_s3  # noqa: E402

logger = logging.getLogger(__name__)

STATE_FILE = Path.home() / ".local/state/my_family_budget/uploaded_statements.json"
SOURCES = {"Binleumi": "leumi", "Bit": "bit", "IsraCard": "isracard"}
EXTENSIONS = {".xls", ".xlsx", ".csv"}
ISRACARD_BANK_NAME = re.compile(r"(\d{4})_(0[1-9]|1[0-2])_(\d{4})")  # 1111_12_2026


def build_file_name(source: str, path: Path) -> str:
    """The name in S3. The bank names Isracard files card_MM_YYYY, they are stored as card_YYYY_MM."""
    if source == "isracard" and (match := ISRACARD_BANK_NAME.fullmatch(path.stem)):
        card, month, year = match.groups()
        return f"{card}_{year}_{month}{path.suffix}"
    return path.name


def upload_statements(folder: Path, bucket: str, state_file: Path) -> int:
    """Uploads the statements whose content differs from the last upload."""
    if not folder.is_dir():
        raise NotADirectoryError(f"No statements folder: {folder}")
    state_file.parent.mkdir(parents=True, exist_ok=True)
    uploaded = json.loads(state_file.read_text()) if state_file.exists() else {}
    count = 0
    for subfolder, source in SOURCES.items():
        paths = [p for p in sorted((folder / subfolder).rglob("*")) if p.suffix.lower() in EXTENSIONS]
        # The same statement may be there under both names: the newest file is sent.
        paths.sort(key=lambda p: p.stat().st_mtime)
        newest = {build_s3_key(source, build_file_name(source, p)): p for p in paths}
        for s3_key, path in sorted(newest.items()):
            file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            if uploaded.get(s3_key) == file_hash:
                continue
            upload_file_to_s3(path, bucket, s3_key, {})
            uploaded[s3_key] = file_hash
            state_file.write_text(json.dumps(uploaded, indent=2))
            count += 1
    return count


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    load_dotenv()
    count = upload_statements(
        Path(os.environ["BANK_STATEMENTS_FOLDER"]), os.environ["AWS_S3_LANDING_BUCKET_NAME"], STATE_FILE
    )
    logger.info(f"Uploaded {count} statements")
