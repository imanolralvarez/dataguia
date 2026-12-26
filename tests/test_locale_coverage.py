"""Every code the app can produce must have a text, and its parameters must be available."""

import pytest

from dataguia.advisor import RULES, Cardinality
from dataguia.agent.models import ASK_USER, LEAVE, NO, YES, Tool
from dataguia.i18n import get_translator, placeholders
from dataguia.ingestion import IngestionErrorCode
from dataguia.llm import LLMErrorCode, ProviderKind
from dataguia.modeling.gold_models import ControlReason
from dataguia.modeling.metrics import METRICS
from dataguia.profiling.table_kind import TableKind
from dataguia.profiling.types import ValueType
from dataguia.settings import Locale
from dataguia.sql_guard import GuardErrorCode
from dataguia.validation import FindingCode, FixId, Severity
from tests.validation.helpers import find, validate
from tests.validation.test_rules import CASES

MODEL_PROBLEMS = [
    "no_facts",
    "no_silver",
    "newer_not_clean",
    "silver_outdated",
    "needs_number",
    "needs_date",
    "no_total",
    "relation_missing",
    "relation_pending",
    "zeros_collide",
    "joined_by_name",
]
QUALITY = [
    "not_null",
    "unique",
    "relationship",
    "same_rows",
    "same_total",
    "one_name",
    "non_negative",
    "date_range",
    "fresh",
    "volume",
]
GOLD_TABLES = [
    "fact_sales",
    "fact_stock",
    "fact_expenses",
    "dim_product",
    "dim_customer",
    "dim_seller",
    "dim_branch",
    "dim_date",
]

KEYS = [
    *(f"findings.{c.value}.{part}" for c in FindingCode for part in ("title", "message", "why")),
    *(f"rule_names.{c.value}" for c in FindingCode),
    *(f"fixes.{f.value}" for f in FixId),
    *(f"groups.{f.value}" for f in FixId),
    *(f"agent_steps.{tool.value}" for tool in Tool),
    *(f"agent_choices.{choice}" for choice in (ASK_USER, LEAVE, NO, YES)),
    *(
        f"agent_evidence.{code}"
        for code in ("measured", "usual", "return", "connection", "quality")
    ),
    *(
        f"agent_notes.{note}"
        for note in (
            "model_failed",
            "not_measured",
            "empties_cells",
            "deletes_rows",
            "changes_nothing",
            "looks_like_return",
            "only_you_know",
            "weak_connection",
        )
    ),
    *(f"advice.{r.have.value}_{r.suggest.value}" for r in RULES),
    *(f"join_concepts.{r.join_concepts[0]}" for r in RULES),
    *(f"questions.{k.value}" for k in TableKind),
    *(f"cardinality.{c.value}" for c in Cardinality),
    *(f"severity.{s.value}" for s in Severity),
    *(f"types.{v.value}" for v in ValueType),
    *(f"kinds.{k.value}" for k in TableKind),
    *(f"errors.{e.value}" for e in IngestionErrorCode),
    *(f"metrics.{m.id}.{part}" for m in METRICS for part in ("name", "help")),
    *(f"model_problems.{code}" for code in MODEL_PROBLEMS),
    *(f"{part}.{code}" for code in QUALITY for part in ("quality_names", "quality_tests")),
    *(f"gold_tables.{table}" for table in GOLD_TABLES),
    *(f"control.reason.{reason.value}" for reason in ControlReason),
    *(f"errors.ai_{e.value}" for e in LLMErrorCode),
    *(f"ai_providers.{p.value}" for p in ProviderKind if p is not ProviderKind.NONE),
    *(f"errors.sql_{e.value}" for e in GuardErrorCode),
    *(
        f"errors.{code}"
        for code in (
            "invalid_company",
            "model_not_ready",
            "review_changed",
            "nothing_to_undo",
            "agent_limit",
            "not_found",
            "choose_an_option",
            "edited_sql_not_remembered",
            "fix_not_reusable",
            "unreachable",
            "unexpected",
        )
    ),
    *(
        f"audit.{action}"
        for action in (
            "file_loaded",
            "finding_decided",
            "decision_undone",
            "rule_saved",
            "rule_deleted",
            "silver_started",
            "silver_step",
            "silver_built",
            "silver_failed",
            "ai_explained",
            "ai_failed",
            "ai_called",
            "ai_answered",
            "relation_decided",
            "gold_step",
            "gold_built",
            "gold_rejected",
            "gold_failed",
            "control_total_noted",
            "apply_started",
            "applied",
            "apply_failed",
            "apply_undone",
            "agent_planned",
            "agent_step",
            "agent_recommended",
            "agent_stopped",
            "agent_failed",
        )
    ),
]


@pytest.mark.parametrize("key", KEYS)
def test_code_has_a_text(key: str) -> None:
    assert key in get_translator().catalogs[Locale.ES]


@pytest.mark.parametrize(("code", "column", "data"), [(c, col, bad) for c, col, bad, _ in CASES])
def test_every_question_has_its_words(
    code: FindingCode, column: str, data: dict[str, list[str]]
) -> None:
    """What is asked, why, how to know, and a button for each answer."""
    catalog = get_translator().catalogs[Locale.ES]
    for finding in validate(data).findings:
        if not any(option.loses or not option.is_default for option in finding.options):
            continue  # Fixed on its own, with the final approval.
        available = {"affected", *finding.params, "type"}
        parts = ["question", "why", "how", "keep", *(option.id.value for option in finding.options)]
        for part in parts:
            assert placeholders(catalog[f"asks.{finding.code}.{part}"]) <= available


@pytest.mark.parametrize(("code", "column", "data"), [(c, col, bad) for c, col, bad, _ in CASES])
def test_finding_texts_only_use_available_parameters(
    code: FindingCode, column: str, data: dict[str, list[str | None]]
) -> None:
    finding = find(validate(data), code, column)
    assert finding is not None
    available = {*finding.params, "affected"}
    for catalog in get_translator().catalogs.values():
        for part in ("title", "message", "why"):
            assert placeholders(catalog[f"findings.{code.value}.{part}"]) <= available
