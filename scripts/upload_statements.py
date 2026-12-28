"""Uploads new and changed bank statements from the bank folder to S3."""

import hashlib
import json
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path.cwd()))  # the repo root

from storage.s3 import build_s3_key, upload_file_to_s3  # noqa: E402
from storage.statements import EXTENSIONS, build_file_name  # noqa: E402

logger = logging.getLogger(__name__)

STATE_FILE = Path.home() / ".local/state/my_family_budget/uploaded_statements.json"
SOURCES = {"Binleumi": "leumi", "Bit": "bit", "IsraCard": "isracard"}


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
