"""Advisor: how the user's tables connect and what else is worth uploading."""

from dataguia.advisor.models import (
    Advice,
    AdvisorConfig,
    AdvisorTable,
    Cardinality,
    Recommendation,
    Relation,
)
from dataguia.advisor.recommendations import RULES, recommend
from dataguia.advisor.relations import find_relations

__all__ = [
    "RULES",
    "Advice",
    "AdvisorConfig",
    "AdvisorTable",
    "Cardinality",
    "Recommendation",
    "Relation",
    "find_relations",
    "recommend",
]
