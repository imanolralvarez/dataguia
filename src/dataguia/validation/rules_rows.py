"""Rules that compare rows or columns with each other."""

from collections import Counter

from dataguia.profiling.column import ColumnProfile
from dataguia.profiling.types import ValueType
from dataguia.validation import fixes
from dataguia.validation.context import TableContext, display_name
from dataguia.validation.models import (
    Example,
    Finding,
    FindingCode,
    FixId,
    FixOption,
    Severity,
)

# Codes that identify a row. A phone or a postal code can repeat without being a mistake.
_NOT_KEYS = ("phone", "postal_code")
_MIN_ROWS_FOR_KEY = 2
_SEPARATOR = " | "
# Columns that make each row unique: if they repeat too, the row is a real copy.
_ROW_IDS = ("invoice", "code")

Row = tuple[str | None, ...]


def _rows(ctx: TableContext) -> list[Row]:
    return list(zip(*(ctx.data[p.name] for p in ctx.profiles), strict=True))


def duplicate_row_numbers(ctx: TableContext) -> dict[int, int]:
    """Row number of each copy -> row number of the first identical row."""
    first: dict[Row, int] = {}
    copies: dict[int, int] = {}
    for number, row in zip(ctx.row_numbers, _rows(ctx), strict=True):
        if row in first:
            copies[number] = first[row]
        else:
            first[row] = number
    return copies


def check_totals(ctx: TableContext) -> list[Finding]:
    """Subtotals and totals mixed with the data: adding the column would count them."""
    totals = ctx.total_rows
    if not totals:
        return []
    labels = set(totals.values())
    names = [p.name for p in ctx.profiles if any(value in labels for _, value in ctx.cells(p.name))]
    option = FixOption(
        id=FixId.DROP_TOTALS,
        sql=[fixes.drop_rows(totals)],
        is_default=True,
        reusable=False,
    )
    return [
        Finding(
            code=FindingCode.TOTAL_ROWS,
            severity=Severity.CRITICAL,
            columns=names,
            affected_rows=len(totals),
            examples=ctx.examples(totals.items()),
            options=[option] if len(totals) <= ctx.config.max_rows_per_fix else [],
            confidence=0.9,
            rows=frozenset(totals),
        )
    ]


def check_duplicates(ctx: TableContext) -> list[Finding]:
    """Identical rows, shown side by side with the original."""
    copies = duplicate_row_numbers(ctx)
    if not copies:
        return []
    by_number = dict(zip(ctx.row_numbers, _rows(ctx), strict=True))
    examples: list[Example] = []
    for copy, original in copies.items():
        for number in (original, copy):
            text = _SEPARATOR.join(value or "" for value in by_number[number])
            examples.append(Example(row=number, value=text))
        if len(examples) >= ctx.config.max_examples:
            break
    names = [profile.name for profile in ctx.profiles]
    # Without an invoice or an id, two equal rows may be two real sales (two coffees
    # sold the same day): the owner decides, nothing is removed on its own.
    identified = bool(ctx.by_concept(*_ROW_IDS))
    option = FixOption(
        id=FixId.DROP_DUPLICATES, sql=[fixes.drop_duplicates(names)], is_default=identified
    )
    return [
        Finding(
            code=FindingCode.DUPLICATE_ROWS if identified else FindingCode.REPEATED_ROWS,
            severity=Severity.HIGH if identified else Severity.MEDIUM,
            columns=names,
            affected_rows=len(copies),
            examples=examples,
            options=[option],
            confidence=0.9 if identified else 0.5,
            needs_question=not identified,
            rows=frozenset(copies),
        )
    ]


def _key_profiles(ctx: TableContext, unique_rows: int) -> list[ColumnProfile]:
    """Columns that look like an identifier: named like a code and almost never repeated."""
    if unique_rows < _MIN_ROWS_FOR_KEY:
        return []
    return [
        p
        for p in ctx.profiles
        if p.concept
        and p.concept.type is ValueType.CODE
        and p.concept.name not in _NOT_KEYS
        and p.distinct >= max(1, unique_rows - p.nulls) * ctx.config.key_unique_ratio
        and p.nulls < p.rows * (1 - ctx.config.key_unique_ratio)
    ]


def check_keys(ctx: TableContext) -> list[Finding]:
    """Repeated or empty identifiers. Exact copies of a row are reported elsewhere."""
    copies = duplicate_row_numbers(ctx)
    findings: list[Finding] = []
    for profile in _key_profiles(ctx, len(ctx.row_numbers) - len(copies)):
        cells = [c for c in ctx.cells(profile.name) if c[0] not in copies]
        times = Counter(value.strip() for _, value in cells)
        repeated = [c for c in cells if times[c[1].strip()] > 1]
        params = {"column": display_name(profile)}
        if repeated:
            repeated.sort(key=lambda c: (c[1].strip(), c[0]))
            findings.append(
                Finding(
                    code=FindingCode.DUPLICATE_KEY,
                    severity=Severity.CRITICAL,
                    columns=[profile.name],
                    affected_rows=len(repeated),
                    examples=[
                        Example(row=row, value=value)
                        for row, value in repeated[: ctx.config.max_examples]
                    ],
                    params=params,
                    confidence=0.8,
                    needs_question=True,
                    rows=frozenset(row for row, _ in repeated),
                )
            )
        present = {row for row, _ in ctx.cells(profile.name)}
        present |= ctx.total_rows.keys()
        empty = [row for row in ctx.row_numbers if row not in present]
        if empty:
            findings.append(
                Finding(
                    code=FindingCode.EMPTY_KEY,
                    severity=Severity.CRITICAL,
                    columns=[profile.name],
                    affected_rows=len(empty),
                    examples=[
                        Example(row=row, value="") for row in empty[: ctx.config.max_examples]
                    ],
                    params=params,
                    confidence=0.8,
                    needs_question=True,
                    rows=frozenset(empty),
                )
            )
    return findings


def _check_total(ctx: TableContext) -> list[Finding]:
    """Total different from quantity times price."""
    columns = ctx.total_columns
    if columns is None or ctx.by_concept("discount", "tax"):
        return []
    q, p, t = ({row: number for row, _, number in ctx.numbers(profile)} for profile in columns)
    rows = [row for row in ctx.row_numbers if row in q and row in p and row in t]
    wrong = [row for row in rows if row not in ctx.explained_totals]
    names = [profile.name for profile in columns]
    tolerance = ctx.config.coherence_tolerance
    # If most rows disagree, the rule doesn't apply to this business, unless the total is
    # always bigger: then it may be the whole order repeated on each line.
    if wrong and len(wrong) > len(rows) * ctx.config.coherence_max_ratio:
        larger = all(t[row] >= q[row] * p[row] - tolerance for row in rows)
        return [_total_larger(ctx, columns, wrong, q, p, t)] if larger else []
    if not wrong:
        return []
    return [
        Finding(
            code=FindingCode.COHERENCE_TOTAL,
            severity=Severity.HIGH,
            columns=names,
            affected_rows=len(wrong),
            examples=[
                Example(
                    row=row,
                    value=f"{q[row]:g} × {p[row]:g} ≠ {t[row]:g}",
                    suggestion=f"{q[row] * p[row]:.2f}",
                )
                for row in wrong[: ctx.config.max_examples]
            ],
            params={
                "quantity": display_name(columns[0]),
                "price": display_name(columns[1]),
                "total": display_name(columns[2]),
            },
            options=[
                FixOption(
                    id=FixId.RECOMPUTE_TOTAL,
                    sql=[fixes.recompute_total(names[0], names[1], names[2], tolerance)],
                )
            ],
            confidence=0.8,
            needs_question=True,
            rows=frozenset(wrong),
        )
    ]


def _total_larger(
    ctx: TableContext,
    columns: tuple[ColumnProfile, ColumnProfile, ColumnProfile],
    wrong: list[int],
    q: dict[int, float],
    p: dict[int, float],
    t: dict[int, float],
) -> Finding:
    """Totals bigger than quantity times price on most rows: an order total, tax or shipping."""
    names = [profile.name for profile in columns]
    sql = fixes.recompute_total(names[0], names[1], names[2], ctx.config.coherence_tolerance)
    return Finding(
        code=FindingCode.TOTAL_LARGER,
        severity=Severity.HIGH,
        columns=names,
        affected_rows=len(wrong),
        examples=[
            Example(
                row=row,
                value=f"{q[row]:g} × {p[row]:g} < {t[row]:g}",
                suggestion=f"{q[row] * p[row]:.2f}",
            )
            for row in wrong[: ctx.config.max_examples]
        ],
        params={
            "quantity": display_name(columns[0]),
            "price": display_name(columns[1]),
            "total": display_name(columns[2]),
        },
        options=[FixOption(id=FixId.RECOMPUTE_TOTAL, sql=[sql])],
        confidence=0.6,
        needs_question=True,
        rows=frozenset(wrong),
    )


def _check_date_order(ctx: TableContext) -> list[Finding]:
    """Delivered before it was ordered."""
    start = ctx.by_concept("order_date", "purchase_date")
    end = ctx.by_concept("delivery_date")
    if not (len(start) == len(end) == 1):
        return []
    starts = {row: parsed.date for row, _, parsed in ctx.dates(start[0])}
    ends = {row: parsed.date for row, _, parsed in ctx.dates(end[0])}
    wrong = [r for r in ctx.row_numbers if r in starts and r in ends and ends[r] < starts[r]]
    if not wrong:
        return []
    return [
        Finding(
            code=FindingCode.COHERENCE_DATES,
            severity=Severity.HIGH,
            columns=[start[0].name, end[0].name],
            affected_rows=len(wrong),
            examples=[
                Example(row=r, value=f"{starts[r].isoformat()} → {ends[r].isoformat()}")
                for r in wrong[: ctx.config.max_examples]
            ],
            params={"start": display_name(start[0]), "end": display_name(end[0])},
            confidence=0.9,
            needs_question=True,
            rows=frozenset(wrong),
        )
    ]


def check_coherence(ctx: TableContext) -> list[Finding]:
    """Columns of the same row that contradict each other."""
    return [*_check_total(ctx), *_check_date_order(ctx)]
