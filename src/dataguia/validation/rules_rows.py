"""Rules that compare rows or columns with each other."""

from collections import Counter

from dataguia.profiling.column import ColumnProfile
from dataguia.profiling.table_kind import TableKind, guess_table_kind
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
    ValidationConfig,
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


def _first_numbers(ctx: TableContext, concept: str) -> dict[int, float]:
    """Row -> number of the first column with that meaning, the one the model uses."""
    columns = ctx.by_concept(concept)
    return {row: number for row, _, number in ctx.numbers(columns[0])} if columns else {}


def _has_tax_inside(
    amounts: list[float], tax: float, price: float | None, config: ValidationConfig
) -> bool | None:
    """Whether what a row charged already carries its tax. ``None`` if the row can't tell.

    It does if without the tax it is quantity times price, or if the tax is 7 % of what is
    left and not of the whole. Something cheap fits both: 0.02 is 7 % of 0.35 and of 0.37.
    """
    # The tiny extra avoids misses from binary rounding.
    cent = config.coherence_tolerance + 1e-9
    left = [amount - tax for amount in amounts]
    if price is not None and any(abs(amount - price) <= cent for amount in left):
        return True
    # Too big to be the tax of this row: maybe it's the whole invoice's. Twice the rate leaves
    # room for cheap things, whose tax is rounded per unit.
    if all(abs(tax) > 2 * rate * abs(amount) for amount in left for rate in config.tax_rates):
        return False

    def is_tax_of(options: list[float]) -> bool:
        # A tax is rounded to the cent: it can be off by half of one.
        return any(abs(tax - rate * o) <= cent / 2 for o in options for rate in config.tax_rates)

    inside, outside = is_tax_of(left), is_tax_of(amounts)
    return inside if inside != outside else None


def _check_tax(ctx: TableContext) -> list[Finding]:
    """A "Total" that already carries the tax of another column, as its own rows show."""
    kind = guess_table_kind(profile.name for profile in ctx.profiles).kind
    totals, taxes = _first_numbers(ctx, "total"), _first_numbers(ctx, "tax")
    taxed = {row: tax for row, tax in taxes.items() if tax and row in totals}
    if kind is not TableKind.SALES or not taxed:
        return []
    price, quantity, tip = (_first_numbers(ctx, c) for c in ("price", "quantity", "tip"))
    shows = {
        row: _has_tax_inside(
            # A restaurant's total may carry the tip too.
            [totals[row], totals[row] - tip.get(row, 0)],
            tax,
            price[row] * quantity.get(row, 1) if row in price else None,
            ctx.config,
        )
        for row, tax in taxed.items()
    }
    proved = [row for row, inside in shows.items() if inside]
    against = sum(inside is False for inside in shows.values())
    ratio = ctx.config.tax_min_ratio
    rates = {number for rate in ctx.config.tax_rates for number in (rate, round(rate * 100, 6))}
    # A column that only says 7 or 0.07 may be the rate, not what was paid: then almost
    # every row has to show it.
    is_rate = {abs(tax) for tax in taxed.values()} <= rates
    needed = ctx.config.type_threshold if is_rate else ratio
    asks = len(proved) >= len(taxed) * needed and against <= len(proved) * ratio
    # Few sales may not show it. If the owner already answered about another month, it's
    # enough that these don't say the opposite.
    if not asks and (is_rate or against >= max(len(proved), 1)):
        return []
    total_column, tax_column = (ctx.by_concept(concept)[0] for concept in ("total", "tax"))
    sql, loses = [fixes.take_out_tax(total_column.name, tax_column.name)], []
    style = total_column.vote.number_style
    if total_column.final_type is ValueType.INTEGER and not style.mixed:
        # A column of whole numbers can't hold the cents that are left.
        sql.insert(0, fixes.convert(total_column.name, ValueType.CURRENCY, style=style.style))
        loses = [text.strip() for row, text in ctx.cells(total_column.name) if row not in totals]
    return [
        Finding(
            code=FindingCode.TAX_IN_TOTAL,
            severity=Severity.HIGH,
            columns=[total_column.name, tax_column.name],
            affected_rows=len(taxed),
            examples=[
                Example(
                    row=row,
                    value=f"{totals[row]:.2f} - {taxed[row]:.2f}",
                    suggestion=f"{totals[row] - taxed[row]:.2f}",
                )
                for row in proved[: ctx.config.max_examples]
            ],
            params={
                "total": display_name(total_column),
                "tax": display_name(tax_column),
                "proved": len(proved),
            },
            options=[FixOption(id=FixId.TAKE_OUT_TAX, sql=sql, loses=sorted(set(loses)))],
            confidence=len(proved) / len(taxed),
            needs_question=True,
            only_by_rule=not asks,
            rows=frozenset(taxed),
        )
    ]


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
    return [*_check_total(ctx), *_check_tax(ctx), *_check_date_order(ctx)]
