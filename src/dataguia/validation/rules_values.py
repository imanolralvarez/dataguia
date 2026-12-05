"""Rules about the values of one column: dates, numbers, text and catalogs."""

import datetime as dt
import re
import statistics
from collections import Counter
from collections.abc import Iterable, Mapping
from difflib import SequenceMatcher, get_close_matches
from functools import lru_cache

from dataguia.profiling.column import ColumnProfile
from dataguia.profiling.concepts import load_dictionary
from dataguia.profiling.dates import DateFormat, looks_like_date, parse_date
from dataguia.profiling.types import ValueType
from dataguia.profiling.values import normalize_text
from dataguia.validation import fixes
from dataguia.validation.context import Cell, TableContext, display_name
from dataguia.validation.models import (
    Example,
    Finding,
    FindingCode,
    FixId,
    FixOption,
    Severity,
)

_POSITIVE_CONCEPTS = ("quantity", "price", "cost", "total")
_NON_ZERO_CONCEPTS = ("price", "cost")
_CATALOG_CONCEPTS = ("province", "country", "currency")
_CATALOG_MIN_SIMILARITY = 0.75
_DIGITS = re.compile(r"\d+")
_WORDS = re.compile(r"[\s\-_/.]+")
# Sizes and similar short words (S, M, XL, 32): a different one is a different product.
_VARIANT_LENGTH = 3
_MIN_WORDS_FOR_VARIANT = 2
_MESSY_SPACES = re.compile(r"^\s|\s$|\s{2,}")
_HAS_TIME = re.compile(r"\d[ T]\d{1,2}:\d{2}")


def _report(
    ctx: TableContext,
    profile: ColumnProfile,
    code: FindingCode,
    severity: Severity,
    cells: Iterable[Cell],
    options: list[FixOption] | None = None,
    confidence: float = 1.0,
    *,
    ask: bool = True,
    **params: str | int | float,
) -> list[Finding]:
    """Build a finding, or nothing when no cell is affected."""
    found = list(cells)
    if not found:
        return []
    return [
        Finding(
            code=code,
            severity=severity,
            columns=[profile.name],
            affected_rows=len(found),
            examples=ctx.examples(found),
            params={"column": display_name(profile), **params},
            options=options or [],
            confidence=confidence,
            needs_question=ask,
            rows=frozenset(row for row, _ in found),
        )
    ]


def _clear_option(ctx: TableContext, profile: ColumnProfile, cells: list[Cell]) -> list[FixOption]:
    if len(cells) > ctx.config.max_rows_per_fix:
        return []
    return [
        FixOption(
            id=FixId.CLEAR,
            sql=[fixes.clear(profile.name, [row for row, _ in cells])],
            loses=sorted({value.strip() for _, value in cells}),
            reusable=False,
        )
    ]


# ---------------------------------------------------------------- dates


def check_dates(ctx: TableContext) -> list[Finding]:
    """Dates that can't exist, are too far away, or lost their format in Excel."""
    findings: list[Finding] = []
    limit = ctx.today + dt.timedelta(days=ctx.config.max_future_days)
    for profile in ctx.date_profiles():
        dates = ctx.dates(profile)
        impossible = [
            cell
            for cell in ctx.cells(profile.name)
            if looks_like_date(cell[1])
            and all(parse_date(cell[1], day_first=first) is None for first in (True, False))
        ]
        serial = [(r, t) for r, t, d in dates if d.format is DateFormat.EXCEL_SERIAL]
        is_delivery = profile.concept is not None and profile.concept.name == "delivery_date"
        future = [] if is_delivery else [(r, t) for r, t, d in dates if d.date > limit]
        old = [(r, t) for r, t, d in dates if d.date.year < ctx.config.oldest_year]
        with_time = [(r, t) for r, t, _ in dates if _HAS_TIME.search(t)]
        findings += _report(ctx, profile, FindingCode.DATE_IMPOSSIBLE, Severity.HIGH, impossible)
        findings += _report(
            ctx, profile, FindingCode.DATE_EXCEL_SERIAL, Severity.MEDIUM, serial, ask=False
        )
        findings += _report(
            ctx,
            profile,
            FindingCode.DATE_FUTURE,
            Severity.MEDIUM,
            future,
            _clear_option(ctx, profile, future),
        )
        findings += _report(
            ctx,
            profile,
            FindingCode.DATE_TOO_OLD,
            Severity.MEDIUM,
            old,
            _clear_option(ctx, profile, old),
            year=ctx.config.oldest_year,
        )
        findings += _report(
            ctx, profile, FindingCode.DATE_HAS_TIME, Severity.LOW, with_time, ask=False
        )
    return findings


# ---------------------------------------------------------------- numbers


def _outliers(ctx: TableContext, profile: ColumnProfile) -> tuple[list[Cell], float, float]:
    """Values far outside the usual range (interquartile rule)."""
    # Total rows and returns don't say what a usual sale is.
    returns = _returns(ctx)
    numbers = [
        n for n in ctx.numbers(profile) if n[0] not in ctx.total_rows and n[0] not in returns
    ]
    if len(numbers) < ctx.config.outlier_min_values:
        return [], 0.0, 0.0
    q1, _, q3 = statistics.quantiles((n for _, _, n in numbers), n=4)
    margin = (q3 - q1) * ctx.config.outlier_iqr_factor
    if margin == 0:
        return [], 0.0, 0.0
    low, high = q1 - margin, q3 + margin
    unusual = [(r, t, n) for r, t, n in numbers if not low <= n <= high]
    # Said as the values that really are usual: a negative "usual" total confuses.
    inside = [n for _, _, n in numbers if low <= n <= high]
    if inside:
        low, high = min(inside), max(inside)
    if ctx.total_columns and profile is ctx.total_columns[2]:
        # If quantity times price explains it, an error would be in one of those two.
        unusual = [number for number in unusual if number[0] not in ctx.explained_totals]
    usual = usual_for_product(ctx, unusual, numbers)
    return [(r, t) for r, t, _ in unusual if r not in usual], low, high


def usual_for_product(
    ctx: TableContext,
    unusual: list[tuple[int, str, float]],
    numbers: list[tuple[int, str, float]],
) -> set[int]:
    """Rows whose number is close to what the same product usually has."""
    products = ctx.by_concept("product_code") or ctx.by_concept("product")
    if not products or not unusual:
        return set()
    product = {row: normalize_text(text) for row, text in ctx.cells(products[0].name)}
    by_product: dict[str, list[tuple[int, float]]] = {}
    for row, _, number in numbers:
        if row in product:
            by_product.setdefault(product[row], []).append((row, number))
    usual: set[int] = set()
    for row, _, number in unusual:
        peers = [n for r, n in by_product.get(product.get(row, ""), []) if r != row]
        if len(peers) < ctx.config.outlier_min_peers:
            continue
        # The ratio is positive only if both have the same sign.
        middle = statistics.median(peers)
        ratio = number / middle if middle else 0.0
        if 1 / ctx.config.outlier_peer_ratio <= ratio <= ctx.config.outlier_peer_ratio:
            usual.add(row)
    return usual


def _returns(ctx: TableContext) -> frozenset[int]:
    """Rows that are returns: quantity and total both negative, at a positive price."""
    if ctx.total_columns is None:
        return frozenset()
    quantity, price, total = (
        {row: number for row, _, number in ctx.numbers(profile)} for profile in ctx.total_columns
    )
    return frozenset(
        row
        for row, number in total.items()
        if number < 0 and quantity.get(row, 0) < 0 and price.get(row, -1) >= 0
    )


def check_numbers(ctx: TableContext) -> list[Finding]:
    """Negative, zero and unusual numbers. They are reported, never removed alone.

    A return (quantity and total both negative) is not a mistake: it is only mentioned.
    """
    findings: list[Finding] = []
    returns = _returns(ctx)
    if returns and ctx.total_columns:
        total = ctx.total_columns[2]
        cells = [(r, t) for r, t, _ in ctx.numbers(total) if r in returns]
        findings += _report(ctx, total, FindingCode.RETURNS_FOUND, Severity.LOW, cells, ask=False)
    for profile in ctx.numeric_profiles():
        concept = profile.concept.name if profile.concept else ""
        numbers = ctx.numbers(profile)
        if concept in _POSITIVE_CONCEPTS or concept == "stock":
            negative = [(r, t) for r, t, n in numbers if n < 0 and r not in returns]
            is_stock = concept == "stock"
            positive = FixOption(id=FixId.MAKE_POSITIVE, sql=[fixes.absolute(profile.name)])
            findings += _report(
                ctx,
                profile,
                FindingCode.NEGATIVE_STOCK if is_stock else FindingCode.NUMBER_NEGATIVE,
                Severity.HIGH if is_stock else Severity.MEDIUM,
                negative,
                [positive, *_clear_option(ctx, profile, negative)],
            )
        if concept in _NON_ZERO_CONCEPTS:
            zeros = [(r, t) for r, t, n in numbers if n == 0]
            if len(zeros) <= len(numbers) * ctx.config.zero_max_ratio:
                findings += _report(
                    ctx,
                    profile,
                    FindingCode.NUMBER_ZERO,
                    Severity.MEDIUM,
                    zeros,
                    _clear_option(ctx, profile, zeros),
                )
        outliers, low, high = _outliers(ctx, profile)
        findings += _report(
            ctx,
            profile,
            FindingCode.NUMBER_OUTLIER,
            Severity.MEDIUM,
            outliers,
            _clear_option(ctx, profile, outliers),
            confidence=0.7,
            low=round(low, 2),
            high=round(high, 2),
        )
    return findings


# ---------------------------------------------------------------- catalogs


@lru_cache
def _catalog(concept: str) -> Mapping[str, str]:
    """Normalized value -> official spelling."""
    entry = load_dictionary("catalogs.json")[concept]
    values: list[str] = entry["values"]  # type: ignore[assignment]
    aliases: list[str] = entry["aliases"]  # type: ignore[assignment]
    return {normalize_text(v): v for v in [*aliases, *values]}


def _catalog_of(profile: ColumnProfile) -> Mapping[str, str]:
    if profile.concept and profile.concept.name in _CATALOG_CONCEPTS:
        return _catalog(profile.concept.name)
    return {}


def check_catalogs(ctx: TableContext) -> list[Finding]:
    """Provinces, countries and currencies that aren't in the reference list."""
    findings: list[Finding] = []
    for profile in ctx.by_concept(*_CATALOG_CONCEPTS):
        catalog = _catalog_of(profile)
        unknown = [c for c in ctx.cells(profile.name) if normalize_text(c[1]) not in catalog]
        suggestions: dict[str, str] = {}
        for value in {value for _, value in unknown}:
            close = get_close_matches(
                normalize_text(value), catalog, n=1, cutoff=_CATALOG_MIN_SIMILARITY
            )
            if close:
                suggestions[value] = catalog[close[0]]
        options = []
        if suggestions:
            sql = [
                fixes.unify(profile.name, good, sorted({bad, " ".join(bad.split())}))
                for bad, good in sorted(suggestions.items())
            ]
            options.append(FixOption(id=FixId.USE_CATALOG, sql=sql))
        options += _clear_option(ctx, profile, unknown)
        new = _report(
            ctx,
            profile,
            FindingCode.CATALOG_UNKNOWN,
            Severity.MEDIUM,
            unknown,
            options,
            catalog=profile.concept.name if profile.concept else "",
        )
        for finding in new:
            finding.examples = [
                Example(row=e.row, value=e.value, suggestion=suggestions.get(e.value))
                for e in finding.examples
            ]
        findings += new
    return findings


# ---------------------------------------------------------------- text


def check_whitespace(ctx: TableContext) -> list[Finding]:
    """Extra spaces that make equal values look different."""
    findings: list[Finding] = []
    for profile in ctx.profiles:
        messy = [c for c in ctx.cells(profile.name) if _MESSY_SPACES.search(c[1])]
        option = FixOption(id=FixId.TRIM, sql=[fixes.trim(profile.name)], is_default=True)
        findings += _report(
            ctx,
            profile,
            FindingCode.TEXT_WHITESPACE,
            Severity.LOW,
            messy,
            [option],
            ask=False,
        )
    return findings


def _choose_spelling(forms: Counter[str], catalog: Mapping[str, str]) -> str:
    """Official spelling if there is one; otherwise the most used.

    Normal capitals ("Rosa") win over all capitals or none, even if they are less used.
    """
    official = catalog.get(normalize_text(next(iter(forms))))
    if official:
        return official
    tidy: Counter[str] = Counter()
    for form, times in forms.items():
        tidy[" ".join(form.split())] += times
    return max(
        tidy, key=lambda f: (not f.isupper() and not f.islower(), tidy[f], not f.isascii(), f)
    )


def _unify_sql(column: str, spelling: str, forms: Iterable[str]) -> str | None:
    """Both the raw and the trimmed forms, so it works before and after trimming."""
    variants = {v for form in forms for v in (form, " ".join(form.split()))} - {spelling}
    return fixes.unify(column, spelling, sorted(variants)) if variants else None


def _is_variant(one: str, other: str) -> bool:
    """Two values that differ only in one short word, like a size: "Camisa M", "Camisa L"."""
    a, b = _WORDS.split(one), _WORDS.split(other)
    if len(a) != len(b) or len(a) < _MIN_WORDS_FOR_VARIANT:
        return False
    different = [(x, y) for x, y in zip(a, b, strict=True) if x != y]
    return len(different) == 1 and max(map(len, different[0])) <= _VARIANT_LENGTH


def _similar_pairs(ctx: TableContext, groups: Mapping[str, Counter[str]]) -> dict[str, str]:
    """Rare value -> frequent value that is almost the same. Digits must be identical."""
    by_use = sorted(groups, key=lambda key: (-sum(groups[key].values()), key))
    pairs: dict[str, str] = {}
    for i, frequent in enumerate(by_use):
        if frequent in pairs or len(frequent) < 4:
            continue
        for rare in by_use[i + 1 :]:
            if (
                rare in pairs
                or _DIGITS.findall(rare) != _DIGITS.findall(frequent)
                or _is_variant(frequent, rare)
            ):
                continue
            matcher = SequenceMatcher(None, frequent, rare, autojunk=False)
            limit = ctx.config.similarity
            if matcher.quick_ratio() >= limit and matcher.ratio() >= limit:
                pairs[rare] = frequent
    return pairs


def check_variants(ctx: TableContext) -> list[Finding]:
    """The same value written in several ways. Nothing is merged without approval."""
    findings: list[Finding] = []
    for profile in ctx.profiles:
        if profile.final_type is not ValueType.TEXT:
            continue
        catalog = _catalog_of(profile)
        groups: dict[str, Counter[str]] = {}
        for _, value in ctx.cells(profile.name):
            groups.setdefault(normalize_text(value), Counter())[value] += 1
        spelling = {key: _choose_spelling(forms, catalog) for key, forms in groups.items()}

        # Same letters, different capitals, accents or spaces.
        repeated = {
            key: forms
            for key, forms in groups.items()
            if len({" ".join(form.split()) for form in forms}) > 1
        }
        sql = [
            statement
            for key, forms in repeated.items()
            if (statement := _unify_sql(profile.name, spelling[key], forms))
        ]
        cells = [
            c
            for c in ctx.cells(profile.name)
            if normalize_text(c[1]) in repeated and c[1] != spelling[normalize_text(c[1])]
        ]
        option = FixOption(id=FixId.UNIFY, sql=sql, is_default=True, reusable=False)
        findings += _report(
            ctx,
            profile,
            FindingCode.TEXT_VARIANTS,
            Severity.MEDIUM,
            cells,
            [option],
            confidence=0.95,
            ask=False,
            groups=len(repeated),
            canonical=", ".join(sorted(spelling[key] for key in repeated)[:5]),
        )

        # Almost the same letters: probably a typing mistake.
        if len(groups) > ctx.config.similarity_max_distinct:
            continue
        # Two official names, such as Panamá and Panamá Oeste, are never a mistake.
        candidates = {
            key: forms for key, forms in groups.items() if not (key in catalog and catalog)
        }
        known = {key: forms for key, forms in groups.items() if key in catalog}
        pairs = {
            rare: frequent
            for rare, frequent in _similar_pairs(ctx, {**known, **candidates}).items()
            if not (rare in catalog and frequent in catalog)
        }
        sql = [
            statement
            for rare, frequent in pairs.items()
            if (statement := _unify_sql(profile.name, spelling[frequent], groups[rare]))
        ]
        option = FixOption(id=FixId.UNIFY, sql=sql, reusable=False)
        new = _report(
            ctx,
            profile,
            FindingCode.TEXT_SIMILAR,
            Severity.MEDIUM,
            [c for c in ctx.cells(profile.name) if normalize_text(c[1]) in pairs],
            [option],
            confidence=0.7,
            groups=len(pairs),
        )
        for finding in new:
            finding.examples = [
                Example(
                    row=e.row,
                    value=e.value,
                    suggestion=spelling[pairs[normalize_text(e.value)]],
                )
                for e in finding.examples
            ]
        findings += new
    return findings
