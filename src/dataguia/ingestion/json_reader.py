"""Read JSON files made of lists of records."""

import json
from collections.abc import Mapping

from dataguia.ingestion.errors import IngestionError, IngestionErrorCode
from dataguia.ingestion.models import NumberedRow


def _to_text(value: object) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def _flatten(record: Mapping[str, object]) -> dict[str, str | None]:
    """Open one level of nesting; deeper values are kept as JSON text."""
    flat: dict[str, str | None] = {}
    for key, value in record.items():
        if isinstance(value, Mapping):
            for inner_key, inner_value in value.items():
                flat[f"{key}.{inner_key}"] = _to_text(inner_value)
        else:
            flat[key] = _to_text(value)
    return flat


def _is_record_list(value: object) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(v, dict) for v in value)


def read_json_tables(content: bytes) -> list[tuple[str | None, list[NumberedRow]]]:
    """Return ``(name, rows)`` per list of records. The first row has the names."""
    # Numbers are kept as text so "1.50" or very long codes don't change.
    data = json.loads(content, parse_float=str, parse_int=str)
    lists: list[tuple[str | None, list[dict[str, object]]]] = []
    if _is_record_list(data):
        lists.append((None, data))
    elif isinstance(data, dict):
        lists += [(key, value) for key, value in data.items() if _is_record_list(value)]
    if not lists:
        raise IngestionError(IngestionErrorCode.NO_TABLES)

    tables: list[tuple[str | None, list[NumberedRow]]] = []
    for name, records in lists:
        flat = [_flatten(record) for record in records]
        keys = list(dict.fromkeys(key for record in flat for key in record))
        rows = [NumberedRow(0, [*keys])]
        rows += [NumberedRow(i, [r.get(key) for key in keys]) for i, r in enumerate(flat, 1)]
        tables.append((name, rows))
    return tables
