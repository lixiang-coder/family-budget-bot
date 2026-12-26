"""Card numbers give way to the card owner's name; everything else stays as in the file."""

from pathlib import Path

import pytest

from budget_core.parsers import bit, isracard, leumi
from ingestion.anonymize import UnknownCardError, anonymize, parse_card_owners

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "statements"
OWNERS = parse_card_owners('{"Anna": ["1111", "2222"], "Boris": ["3333"]}')


def _read(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def test_an_isracard_copy_is_named_after_the_owner() -> None:
    data = _read("isracard/1111_06_2026.xlsx")
    copy = anonymize("isracard", "1111_06_2026.xlsx", data, OWNERS)

    assert (copy.name, copy.card_owner) == ("Anna_06_2026", "Anna")
    assert copy.statement == isracard.parse(data)


def test_two_cards_of_one_owner_give_different_copies() -> None:
    data = _read("isracard/1111_06_2026.xlsx")
    first = anonymize("isracard", "1111_06_2026.xlsx", data, OWNERS)
    second = anonymize("isracard", "2222_06_2026.xlsx", data, OWNERS)

    assert second.card_owner == first.card_owner == "Anna"
    assert (first.name, second.name) == ("Anna_06_2026", "Anna-2_06_2026")


def test_leumi_card_lines_name_the_owner_and_other_lines_stay() -> None:
    data = _read("leumi/FibiSave0000_06.xls")
    parsed = leumi.parse(data)
    copy = anonymize("leumi", "FibiSave_2026_06.xls", data, OWNERS)

    assert (copy.name, copy.card_owner) == ("FibiSave_2026_06", None)
    changed = [
        (before.description, after.description)
        for before, after in zip(parsed.rows, copy.statement.rows, strict=True)
        if before != after
    ]
    assert changed and set(changed) == {("ISRACARD - 1111", "ISRACARD - Anna")}


def test_a_bit_copy_keeps_every_value() -> None:
    data = _read("bit/bit_transactions_2026.csv")
    copy = anonymize("bit", "bit_transactions_2026.csv", data, OWNERS)

    assert (copy.name, copy.card_owner) == ("bit_transactions_2026", None)
    assert copy.statement == bit.parse(data)


@pytest.mark.parametrize(
    ("source", "file_name", "fixture"),
    [
        ("isracard", "9876_06_2026.xlsx", "isracard/1111_06_2026.xlsx"),
        ("isracard", "june.xlsx", "isracard/1111_06_2026.xlsx"),
        ("leumi", "FibiSave_2026_06.xls", "leumi/FibiSave0000_06.xls"),
    ],
)
def test_an_unknown_card_is_an_error_without_the_number(source: str, file_name: str, fixture: str) -> None:
    owners = parse_card_owners('{"Boris": ["3333"]}')
    with pytest.raises(UnknownCardError) as error:
        anonymize(source, file_name, _read(fixture), owners)
    assert "9876" not in str(error.value) and "1111" not in str(error.value)


@pytest.mark.parametrize(
    "text", ["", "[]", '{"Anna": "1111"}', '{"Anna": ["11"]}', '{"Anna": ["1111"], "Boris": ["1111"]}', '{"": ["1111"]}']
)
def test_a_wrong_owner_list_is_an_error_without_the_numbers(text: str) -> None:
    with pytest.raises(ValueError) as error:
        parse_card_owners(text)
    assert "11" not in str(error.value)
