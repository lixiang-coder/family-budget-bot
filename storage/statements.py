"""Statement file names in S3. The computer (scripts/upload_statements.py) and the bot use the same ones.

A file replaces the stored one with the same name, so the name must say which period it covers:
FibiSave_2026_12.xls, 1111_2026_12.xlsx (card, month of the charge), bit_transactions_2026.csv (a whole year).
"""
import re
from pathlib import PurePath

EXTENSIONS = {".xls", ".xlsx", ".csv"}
ISRACARD_BANK_NAME = re.compile(r"(\d{4})_(0[1-9]|1[0-2])_(\d{4})")  # 1111_12_2026

_MONTH = r"\d{4}_(?:0[1-9]|1[0-2])"
_FULL_NAMES = {
    "leumi": re.compile(rf"FibiSave_{_MONTH}(?:-(?:0[1-9]|1[0-2]))?"),
    "isracard": re.compile(rf"\d{{4}}_{_MONTH}"),
    "bit": re.compile(r"bit_transactions_\d{4}"),
}
_SOURCE_MARKS = {
    "leumi": re.compile(r"fibisave", re.IGNORECASE),
    "isracard": re.compile(r"\d{4}_"),
    "bit": re.compile(r"bit", re.IGNORECASE),
}
_COPY_MARK = re.compile(r"(?: ?\(\d+\)|[ -]\d)$")  # a phone names a second download "name (1)" or "name-2"


def build_file_name(source: str, path: PurePath) -> str:
    """The name in S3. The bank names Isracard files card_MM_YYYY, they are stored as card_YYYY_MM."""
    if source == "isracard" and (match := ISRACARD_BANK_NAME.fullmatch(path.stem)):
        card, month, year = match.groups()
        return f"{card}_{year}_{month}{path.suffix}"
    return path.name


def detect_source(file_name: str) -> str | None:
    """The bank, if the file name shows it."""
    return next((source for source, mark in _SOURCE_MARKS.items() if mark.match(file_name)), None)


def find_card(file_name: str) -> str | None:
    """The card number that an Isracard file name starts with."""
    return file_name[:4] if _SOURCE_MARKS["isracard"].match(file_name) else None


def full_name(source: str, file_name: str) -> str | None:
    """The name in S3 if the file name already has everything, otherwise None."""
    path = PurePath(file_name)
    name = build_file_name(source, path.with_stem(_COPY_MARK.sub("", path.stem)))
    return name if _FULL_NAMES[source].fullmatch(PurePath(name).stem) else None


def name_for_period(source: str, period: str, suffix: str, card: str | None = None) -> str:
    """The name in S3 from the user's answers. The period is YYYY_MM, or YYYY for Bit."""
    stem = {"leumi": f"FibiSave_{period}", "isracard": f"{card}_{period}", "bit": f"bit_transactions_{period}"}[source]
    if not _FULL_NAMES[source].fullmatch(stem):
        raise ValueError("Not a statement period or card")
    return f"{stem}{suffix}"
