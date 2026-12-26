"""Replaces card numbers in a parsed statement with the card owner's name.

Everything else stays as in the file. The number is in two places: at the start of an
Isracard file name and in the card lines of a Leumi statement (ISRACARD - 1111).
Error messages never show a number, because they end up in the logs.
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePosixPath

from budget_core.models import BitStatement, IsracardStatement, LeumiRow, LeumiStatement
from budget_core.parsers import bit, isracard, leumi

Statement = BitStatement | IsracardStatement | LeumiStatement

PARSERS: dict[str, Callable[[bytes], Statement]] = {
    bit.SOURCE: bit.parse,
    isracard.SOURCE: isracard.parse,
    leumi.SOURCE: leumi.parse,
}
CARD = re.compile(r"\d{4}")
ISRACARD_FILE_NAME = re.compile(r"(\d{4})(_.+)")  # 1111_2026_12
LEUMI_CARD_LINE = re.compile(r"(ISRACARD\D*)(\d+)")


class UnknownCardError(ValueError):
    """The card has no owner in the list, so its number cannot be replaced."""


@dataclass(frozen=True)
class CardOwner:
    name: str
    # Tells the cards of one owner apart: Anna, Anna-2, ...
    label: str


@dataclass(frozen=True)
class AnonymizedStatement:
    name: str  # the file name without the extension and the card number
    card_owner: str | None  # Isracard only: the other files are not about one card
    statement: Statement


def parse_card_owners(text: str) -> dict[str, CardOwner]:
    """Card number -> owner, from JSON like {"Anna": ["1111", "2222"], "Boris": ["3333"]}.

    The label depends on the card's place in the list, so new cards go to the end.
    """
    try:
        cards_by_name = json.loads(text)
    except json.JSONDecodeError:
        raise ValueError("The card owners are not valid JSON") from None
    if not isinstance(cards_by_name, dict):
        raise ValueError("The card owners must be a JSON object: name -> list of cards")

    owners: dict[str, CardOwner] = {}
    for name, cards in cards_by_name.items():
        if not name.strip() or not isinstance(cards, list):
            raise ValueError("Every card owner needs a name and a list of cards")
        for position, card in enumerate(cards, start=1):
            if not isinstance(card, str) or not CARD.fullmatch(card):
                raise ValueError("A card must be a string of its last 4 digits")
            if card in owners:
                raise ValueError("A card is listed twice")
            owners[card] = CardOwner(name, name if position == 1 else f"{name}-{position}")
    return owners


def anonymize(source: str, file_name: str, data: bytes, owners: dict[str, CardOwner]) -> AnonymizedStatement:
    statement = PARSERS[source](data)
    name = PurePosixPath(file_name).stem
    card_owner = None
    if isinstance(statement, IsracardStatement):
        match = ISRACARD_FILE_NAME.fullmatch(name)
        if match is None:
            raise UnknownCardError("The Isracard file name does not start with a card number")
        owner = _owner(match[1], owners)
        name, card_owner = owner.label + match[2], owner.name
    elif isinstance(statement, LeumiStatement):
        rows = tuple(_name_the_card(row, owners) for row in statement.rows)
        statement = statement.model_copy(update={"rows": rows})
    return AnonymizedStatement(name, card_owner, statement)


def _name_the_card(row: LeumiRow, owners: dict[str, CardOwner]) -> LeumiRow:
    description = LEUMI_CARD_LINE.sub(lambda m: m[1] + _owner(m[2], owners).label, row.description)
    return row.model_copy(update={"description": description})


def _owner(card: str, owners: dict[str, CardOwner]) -> CardOwner:
    if card not in owners:
        raise UnknownCardError("The statement has a card without an owner in the list")
    return owners[card]
