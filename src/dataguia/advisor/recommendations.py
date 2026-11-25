"""Which other tables are worth uploading, following the rules of the plan."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from dataguia.advisor.models import AdvisorTable, Recommendation
from dataguia.profiling.table_kind import TableKind


@dataclass(frozen=True)
class AdviceRule:
    """If the user has ``have``, recommend ``suggest``, joined by one of the concepts."""

    have: TableKind
    suggest: TableKind
    join_concepts: tuple[str, ...]


_PRODUCT = ("product_code", "product", "code")
_CUSTOMER = ("customer_id", "customer")
_DATE = ("date", "order_date")

RULES: tuple[AdviceRule, ...] = (
    AdviceRule(TableKind.SALES, TableKind.INVENTORY, _PRODUCT),
    AdviceRule(TableKind.SALES, TableKind.PRODUCTS, _PRODUCT),
    AdviceRule(TableKind.SALES, TableKind.CUSTOMERS, _CUSTOMER),
    AdviceRule(TableKind.SALES, TableKind.EXPENSES, _DATE),
    AdviceRule(TableKind.INVENTORY, TableKind.SALES, _PRODUCT),
    AdviceRule(TableKind.INVENTORY, TableKind.PURCHASES, _PRODUCT),
    AdviceRule(TableKind.CUSTOMERS, TableKind.SALES, _CUSTOMER),
    AdviceRule(TableKind.PRODUCTS, TableKind.SALES, _PRODUCT),
    AdviceRule(TableKind.PURCHASES, TableKind.INVENTORY, _PRODUCT),
    AdviceRule(TableKind.EXPENSES, TableKind.SALES, _DATE),
)


def _join_column(table: AdvisorTable, concepts: Sequence[str]) -> str | None:
    """Original name of the first column that can connect, in order of preference."""
    for concept in concepts:
        for profile in table.profiles:
            if profile.concept and profile.concept.name == concept:
                return profile.original or profile.name
    return None


def recommend(
    tables: Sequence[AdvisorTable], already: Collection[TableKind | None] = ()
) -> list[Recommendation]:
    """Recommend only what the user doesn't have yet, each thing once.

    ``already`` adds kinds the user has in tables that aren't being looked at.
    """
    have = {table.kind for table in tables} | set(already)
    advice: dict[tuple[TableKind, TableKind], Recommendation] = {}
    for rule in RULES:
        if rule.suggest in have:
            continue
        for table in tables:
            if table.kind is not rule.have:
                continue
            column = _join_column(table, rule.join_concepts)
            key = (rule.have, rule.suggest)
            # Prefer the table that already has the column to connect.
            if key in advice and (advice[key].join_column or column is None):
                continue
            advice[key] = Recommendation(
                from_kind=rule.have,
                from_table=table.name,
                kind=rule.suggest,
                join_column=column,
                join_concept=rule.join_concepts[0],
            )
    return list(advice.values())
