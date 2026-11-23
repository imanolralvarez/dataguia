"""Guess what a table is about: sales, inventory, customers..."""

from collections.abc import Iterable
from enum import StrEnum
from functools import lru_cache

from pydantic import BaseModel

from dataguia.profiling.concepts import find_concept, load_dictionary

BONUS_WEIGHT = 0.25


class TableKind(StrEnum):
    """Kinds of tables a small business usually has."""

    SALES = "sales"
    INVENTORY = "inventory"
    CUSTOMERS = "customers"
    PRODUCTS = "products"
    PURCHASES = "purchases"
    EXPENSES = "expenses"


class KindGuess(BaseModel):
    """Most likely kind and the columns that support it."""

    kind: TableKind | None
    evidence: list[str] = []


class _Rule(BaseModel):
    any_of: list[list[str]]
    bonus: list[str]
    unless: list[str]


@lru_cache
def _rules() -> dict[TableKind, _Rule]:
    return {
        TableKind(name): _Rule.model_validate(entry)
        for name, entry in load_dictionary("table_kinds.json").items()
    }


def guess_table_kind(columns: Iterable[str]) -> KindGuess:
    """Every group of ``any_of`` needs a column; extra matching columns break ties."""
    by_concept = {c.name: column for column in columns if (c := find_concept(column))}
    best, best_score, evidence = None, 0.0, list[str]()
    for kind, rule in _rules().items():
        if any(concept in by_concept for concept in rule.unless):
            continue
        groups = [[c for c in group if c in by_concept] for group in rule.any_of]
        if not all(groups):
            continue
        matched = {c for group in groups for c in group}
        bonus = {c for c in rule.bonus if c in by_concept}
        score = len(matched) + BONUS_WEIGHT * len(bonus)
        if score > best_score:
            best, best_score = kind, score
            evidence = [by_concept[c] for c in sorted(matched | bonus)]
    return KindGuess(kind=best, evidence=evidence)
