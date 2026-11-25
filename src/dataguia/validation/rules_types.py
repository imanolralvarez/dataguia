"""Type of each column. Produces at most one conversion card per column."""

from collections.abc import Container

from dataguia.profiling.column import ColumnProfile
from dataguia.profiling.dates import parse_date
from dataguia.profiling.numbers import NumberStyle, parse_number
from dataguia.profiling.types import TypeVote, ValueType, fits_type
from dataguia.validation.context import Cell, TableContext, display_name
from dataguia.validation.fixes import convert
from dataguia.validation.models import Finding, FindingCode, FixId, FixOption, Severity

_TEXT_TYPES = frozenset({ValueType.TEXT, ValueType.CODE})


def _misfits(
    ctx: TableContext, profile: ColumnProfile, value_type: ValueType, vote: TypeVote
) -> list[Cell]:
    fits = fits_type(vote, value_type)
    return [cell for cell in ctx.cells(profile.name) if not fits(cell[1].strip())]


def _option(
    profile: ColumnProfile,
    value_type: ValueType,
    misfits: list[Cell],
    total_rows: Container[int],
    *,
    fix: FixId = FixId.CONVERT,
    is_default: bool = True,
    style: NumberStyle | None = None,
    day_first: bool | None = None,
) -> FixOption:
    vote = profile.vote
    kept = [cell for cell in misfits if cell[0] not in total_rows]
    sql = convert(
        profile.name,
        value_type,
        style=vote.number_style.style if style is None else style,
        day_first=vote.day_order.day_first if day_first is None else day_first,
    )
    return FixOption(
        id=fix,
        sql=[sql],
        params={"type": value_type.value, "lost_rows": len(misfits)},
        loses=_values(misfits),
        loses_without_totals=_values(kept) if len(kept) < len(misfits) else None,
        is_default=is_default,
    )


def _values(cells: list[Cell]) -> list[str]:
    return sorted({value.strip() for _, value in cells})


def _finding(
    ctx: TableContext,
    profile: ColumnProfile,
    code: FindingCode,
    value_type: ValueType,
    misfits: list[Cell],
    options: list[FixOption],
    severity: Severity,
    **params: str | int,
) -> Finding:
    cells = list(ctx.cells(profile.name))
    fits = len(cells) - len(misfits)
    return Finding(
        code=code,
        severity=severity,
        columns=[profile.name],
        affected_rows=len(cells),
        examples=ctx.examples(misfits or cells),
        params={
            "column": display_name(profile),
            "type": value_type.value,
            "fits": fits,
            "total": len(cells),
            "exceptions": len(misfits),
            **params,
        },
        options=options,
        confidence=round(fits / len(cells), 4) if cells else 0.0,
        needs_question=not any(option.is_default for option in options)
        or code in (FindingCode.DATE_AMBIGUOUS, FindingCode.NUMBER_MIXED_FORMAT),
        rows=frozenset(row for row, _ in misfits),
    )


def _question(ctx: TableContext, profile: ColumnProfile) -> Finding | None:
    """The name and the content disagree, or no type has a clear majority."""
    vote, concept = profile.vote, profile.concept
    if profile.conflicts and concept:
        code, value_type = FindingCode.TYPE_MISMATCH, concept.type
        severity = Severity.CRITICAL
    elif vote.unclear and not (concept and concept.type in _TEXT_TYPES):
        code, severity = FindingCode.TYPE_UNCLEAR, Severity.HIGH
        value_type = concept.type if concept else vote.candidate
    else:
        return None
    misfits = _misfits(ctx, profile, value_type, vote)
    option = _option(profile, value_type, misfits, ctx.total_rows, is_default=False)
    return _finding(
        ctx,
        profile,
        code,
        value_type,
        misfits,
        [option],
        severity,
        majority=vote.winner.value,
    )


def _dates(ctx: TableContext, profile: ColumnProfile) -> Finding:
    vote = profile.vote
    misfits = _misfits(ctx, profile, ValueType.DATE, vote)
    if vote.day_order.ambiguous:
        options = []
        for fix, day_first in ((FixId.DAY_FIRST, True), (FixId.MONTH_FIRST, False)):
            lost = [
                cell
                for cell in ctx.cells(profile.name)
                if parse_date(cell[1], day_first=day_first) is None
            ]
            options.append(
                _option(
                    profile,
                    ValueType.DATE,
                    lost,
                    ctx.total_rows,
                    fix=fix,
                    is_default=day_first,
                    day_first=day_first,
                )
            )
        return _finding(
            ctx,
            profile,
            FindingCode.DATE_AMBIGUOUS,
            ValueType.DATE,
            misfits,
            options,
            Severity.CRITICAL,
        )
    by_format: dict[str, list[Cell]] = {}
    for row, text, parsed in ctx.dates(profile):
        by_format.setdefault(parsed.format.value, []).append((row, text))
    option = _option(profile, ValueType.DATE, misfits, ctx.total_rows)
    if len(by_format) <= 1:
        severity = Severity.MEDIUM if misfits else Severity.LOW
        code = FindingCode.DATE_CONVERSION
        return _finding(ctx, profile, code, ValueType.DATE, misfits, [option], severity)
    finding = _finding(
        ctx,
        profile,
        FindingCode.DATE_MIXED_FORMATS,
        ValueType.DATE,
        misfits,
        [option],
        Severity.MEDIUM,
        formats=len(by_format),
    )
    # One example per format, and only the unusual formats count against the score.
    groups = sorted(by_format.values(), key=len, reverse=True)
    finding.examples = ctx.examples(group[0] for group in groups)
    finding.rows = frozenset(row for group in groups[1:] for row, _ in group)
    return finding


def _numbers(ctx: TableContext, profile: ColumnProfile) -> Finding:
    vote = profile.vote
    misfits = _misfits(ctx, profile, vote.winner, vote)
    if not vote.number_style.mixed:
        severity = Severity.MEDIUM if misfits else Severity.LOW
        code = FindingCode.TYPE_CONVERSION
        option = _option(profile, vote.winner, misfits, ctx.total_rows)
        return _finding(ctx, profile, code, vote.winner, misfits, [option], severity)
    options = []
    for fix, style in ((FixId.POINT, NumberStyle.POINT), (FixId.COMMA, NumberStyle.COMMA)):
        lost = [cell for cell in ctx.cells(profile.name) if parse_number(cell[1], style) is None]
        options.append(
            _option(
                profile,
                ValueType.CURRENCY if vote.winner is ValueType.CURRENCY else ValueType.DECIMAL,
                lost,
                ctx.total_rows,
                fix=fix,
                is_default=style is vote.number_style.style,
                style=style,
            )
        )
    return _finding(
        ctx,
        profile,
        FindingCode.NUMBER_MIXED_FORMAT,
        vote.winner,
        misfits,
        options,
        Severity.HIGH,
        style=vote.number_style.style.value,
    )


def check_types(ctx: TableContext) -> list[Finding]:
    """One card per column that should change type, or that needs a question."""
    findings: list[Finding] = []
    for profile in ctx.profiles:
        if profile.vote.total == 0:
            continue
        if question := _question(ctx, profile):
            findings.append(_mixed_numbers(ctx, profile) or question)
        elif profile.final_type is ValueType.DATE:
            findings.append(_dates(ctx, profile))
        elif profile.final_type not in _TEXT_TYPES:
            findings.append(_numbers(ctx, profile))
    return findings


def _mixed_numbers(ctx: TableContext, profile: ColumnProfile) -> Finding | None:
    """Two number styles can hide the majority: "1.50" and "1,50" never add up alone."""
    if not profile.vote.number_style.mixed:
        return None
    either = [
        cell
        for cell in ctx.cells(profile.name)
        if any(parse_number(cell[1], style) is not None for style in NumberStyle)
    ]
    if len(either) < profile.vote.total * ctx.config.type_threshold:
        return None
    return _numbers(ctx, profile)
