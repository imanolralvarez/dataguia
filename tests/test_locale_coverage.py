"""Every code the app can produce must have a text, and its parameters must be available."""

import pytest

from dataguia.advisor import RULES, Cardinality
from dataguia.i18n import get_translator, placeholders
from dataguia.ingestion import IngestionErrorCode
from dataguia.llm import LLMErrorCode
from dataguia.profiling.table_kind import TableKind
from dataguia.profiling.types import ValueType
from dataguia.settings import Locale
from dataguia.sql_guard import GuardErrorCode
from dataguia.validation import FindingCode, FixId, Severity
from tests.validation.helpers import find, validate
from tests.validation.test_rules import CASES

KEYS = [
    *(f"findings.{c.value}.{part}" for c in FindingCode for part in ("title", "message", "why")),
    *(f"rule_names.{c.value}" for c in FindingCode),
    *(f"fixes.{f.value}" for f in FixId),
    *(f"advice.{r.have.value}_{r.suggest.value}" for r in RULES),
    *(f"join_concepts.{r.join_concepts[0]}" for r in RULES),
    *(f"questions.{k.value}" for k in TableKind),
    *(f"cardinality.{c.value}" for c in Cardinality),
    *(f"severity.{s.value}" for s in Severity),
    *(f"types.{v.value}" for v in ValueType),
    *(f"kinds.{k.value}" for k in TableKind),
    *(f"errors.{e.value}" for e in IngestionErrorCode),
    *(f"errors.ai_{e.value}" for e in LLMErrorCode),
    *(f"errors.sql_{e.value}" for e in GuardErrorCode),
    *(
        f"errors.{code}"
        for code in (
            "invalid_company",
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
        )
    ),
]


@pytest.mark.parametrize("key", KEYS)
def test_code_has_a_text(key: str) -> None:
    assert key in get_translator().catalogs[Locale.ES]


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
