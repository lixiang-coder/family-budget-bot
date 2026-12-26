"""An anonymized statement as Parquet: its rows, plus the statement fields on every row.

The columns come from the records in budget_core.models. Values are not changed.
"""

import io
from datetime import date
from decimal import Decimal
from enum import Enum
from types import UnionType
from typing import Any, get_args, get_origin

import pyarrow as pa
import pyarrow.parquet as pq

from budget_core.models import BitRow, IsracardRow, LeumiRow
from ingestion.anonymize import AnonymizedStatement

# A value with more decimals is an error, not rounded.
MONEY = pa.decimal128(18, 4)
ROW_MODELS = {"bit": BitRow, "isracard": IsracardRow, "leumi": LeumiRow}


class EmptyStatementError(ValueError):
    """The parser found no rows, most likely because the bank changed the file layout."""


def build_copy_key(source: str, name: str) -> str:
    """Outside the raw prefix `source=`, so a copy never starts the function again."""
    return f"anonymized/source={source}/{name}.parquet"


def to_parquet(copy: AnonymizedStatement) -> bytes:
    statement = copy.statement
    if not statement.rows:
        raise EmptyStatementError(f"No rows in the {statement.source} statement")

    # statement_total and statement_month already have the prefix.
    statement_fields = {
        name if name.startswith("statement_") else f"statement_{name}": name
        for name in type(statement).model_fields
        if name not in {"source", "rows", "parser_version"}
    }
    schema = pa.schema(
        [(name, _arrow_type(field.annotation)) for name, field in ROW_MODELS[statement.source].model_fields.items()]
        + [(column, _arrow_type(type(statement).model_fields[name].annotation)) for column, name in statement_fields.items()]
        + [("card_owner", pa.string()), ("file_name", pa.string()), ("row_number", pa.int32()), ("parser_version", pa.string())]
    )
    shared = {column: getattr(statement, name) for column, name in statement_fields.items()} | {
        "card_owner": copy.card_owner,
        "file_name": copy.name,
        "parser_version": statement.parser_version,
    }
    rows = [row.model_dump() | shared | {"row_number": i} for i, row in enumerate(statement.rows, start=1)]
    buffer = io.BytesIO()
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), buffer)
    return buffer.getvalue()


def _arrow_type(annotation: Any) -> pa.DataType:
    if get_origin(annotation) is UnionType:  # e.g. Decimal | None
        annotation = next(a for a in get_args(annotation) if a is not type(None))
    if annotation is Decimal:
        return MONEY
    if annotation is date:
        return pa.date32()
    if issubclass(annotation, (str, Enum)):
        return pa.string()
    raise TypeError(f"No Parquet type for {annotation!r}")
