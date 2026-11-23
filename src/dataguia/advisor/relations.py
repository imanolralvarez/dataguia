"""Find columns that connect tables, and prove it with the values."""

from collections.abc import Sequence
from itertools import combinations

from dataguia.advisor.models import AdvisorConfig, AdvisorTable, Cardinality, Relation
from dataguia.profiling.column import ColumnProfile
from dataguia.profiling.types import ValueType
from dataguia.profiling.values import normalize_text

# Names of things can connect tables too, when there is no code.
_ENTITY_CONCEPTS = frozenset({"customer", "product", "supplier", "branch", "seller"})
# Codes that describe something but don't identify it.
_NOT_JOINABLE = frozenset({"phone", "postal_code"})


def _concept(profile: ColumnProfile) -> str | None:
    return profile.concept.name if profile.concept else None


def _is_joinable(profile: ColumnProfile) -> bool:
    concept = _concept(profile)
    if concept in _NOT_JOINABLE:
        return False
    return profile.final_type is ValueType.CODE or concept in _ENTITY_CONCEPTS


def _same_meaning(left: ColumnProfile, right: ColumnProfile) -> bool:
    return left.name == right.name or (
        left.concept is not None and _concept(left) == _concept(right)
    )


def _values(table: AdvisorTable, column: str, *, strip_zeros: bool) -> dict[str, str]:
    """Comparable value -> value as the user wrote it."""
    values: dict[str, str] = {}
    for raw in table.data[column]:
        if raw is None or not raw.strip():
            continue
        key = normalize_text(raw)
        if strip_zeros:
            key = key.lstrip("0") or "0"
        values.setdefault(key, raw.strip())
    return values


def _is_unique(table: AdvisorTable, column: str) -> bool:
    present = [normalize_text(v) for v in table.data[column] if v is not None and v.strip()]
    return len(present) == len(set(present))


def _ratio(left: dict[str, str], right: dict[str, str]) -> float:
    return len(left.keys() & right.keys()) / len(left) if left else 0.0


def _compare(
    first: tuple[AdvisorTable, ColumnProfile],
    second: tuple[AdvisorTable, ColumnProfile],
    config: AdvisorConfig,
) -> Relation | None:
    """Measure one pair of columns. The side with repeated values goes on the left."""
    unique = [_is_unique(table, profile.name) for table, profile in (first, second)]
    if unique[0] and not unique[1]:
        first, second = second, first
        unique.reverse()
    (left, left_profile), (right, right_profile) = first, second

    sides = [
        (
            _values(left, left_profile.name, strip_zeros=strip),
            _values(right, right_profile.name, strip_zeros=strip),
        )
        for strip in (False, True)
    ]
    ratio, stripped_ratio = (_ratio(*pair) for pair in sides)
    zeros_differ = stripped_ratio > ratio
    left_values, right_values = sides[1] if zeros_differ else sides[0]
    ratio = max(ratio, stripped_ratio)

    minimum = config.min_match
    if not _same_meaning(left_profile, right_profile):
        if len(left_values) < config.min_distinct_by_content:
            return None
        minimum = config.min_match_by_content
    if ratio < minimum:
        return None
    if unique[1]:
        cardinality = Cardinality.ONE_TO_ONE if unique[0] else Cardinality.MANY_TO_ONE
    else:
        cardinality = Cardinality.MANY_TO_MANY

    def only(a: dict[str, str], b: dict[str, str]) -> list[str]:
        return sorted(a[key] for key in a.keys() - b.keys())[: config.max_examples]

    return Relation(
        left_table=left.name,
        left_column=left_profile.name,
        right_table=right.name,
        right_column=right_profile.name,
        match_ratio=round(ratio, 4),
        cardinality=cardinality,
        same_name=left_profile.name == right_profile.name,
        zeros_differ=zeros_differ,
        needs_question=ratio < config.sure_match
        or zeros_differ
        or cardinality is Cardinality.MANY_TO_MANY,
        only_left=only(left_values, right_values),
        only_right=only(right_values, left_values),
    )


def find_relations(tables: Sequence[AdvisorTable], config: AdvisorConfig) -> list[Relation]:
    """Find the best connections between every pair of tables.

    Each column is used at most once per pair of tables, and the best match wins.
    """
    found: list[Relation] = []
    for first, second in combinations(tables, 2):
        candidates: list[tuple[bool, float, Relation]] = []
        for a in filter(_is_joinable, first.profiles):
            for b in filter(_is_joinable, second.profiles):
                relation = _compare((first, a), (second, b), config)
                if relation:
                    candidates.append((_same_meaning(a, b), relation.match_ratio, relation))
        candidates.sort(key=lambda c: (c[0], c[1]), reverse=True)
        used: set[tuple[str, str]] = set()
        for _, _, relation in candidates:
            ends = {
                (relation.left_table, relation.left_column),
                (relation.right_table, relation.right_column),
            }
            if not ends & used:
                used |= ends
                found.append(relation)
    return found
