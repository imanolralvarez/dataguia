"""The evaluations must tell good answers from bad ones."""

import json
from typing import Any

import pytest

from dataguia.advisor.explain import Explanation
from dataguia.llm import Completion, LLMConfig, LLMError, LLMErrorCode, Message
from dataguia.llm.evals import EvalResult, grade, load_cases, run_case, score

GOOD: dict[str, Any] = {
    "summary": "Cada fila es una venta de la tienda, con el producto y el total.",
    "columns": [
        {"name": name, "meaning": "Explica algo de cada venta."}
        for name in ("fecha", "sku", "total")
    ],
    "questions": ["¿Cuál es el producto que más se vende?"],
    "recommendations": [{"kind": "inventory", "reason": "Con sku sabrás qué se agota."}],
}
CASE = load_cases()[0]


class Fixed:
    """Always gives the same answer, or fails."""

    name = "fixed"
    model = "test"
    is_local = True

    def __init__(self, answer: str | None) -> None:
        self.answer = answer
        self.seen = ""

    def complete(self, messages: list[Message], schema: dict[str, Any]) -> Completion:
        self.seen += messages[-1].content
        if self.answer is None:
            raise LLMError(LLMErrorCode.TIMEOUT)
        return Completion(text=self.answer, model=self.model)

    def check(self) -> LLMErrorCode | None:
        return None


def _grade(**changes: Any) -> dict[str, bool]:
    answer = Explanation.model_validate({**GOOD, **changes})
    return grade(CASE, answer, ["inventory"])


def test_a_good_answer_passes_everything() -> None:
    assert all(_grade().values())


@pytest.mark.parametrize(
    ("check", "change"),
    [
        (
            "language",
            {
                "summary": "Each row is one venta of the store and the total you get.",
                "questions": ["Which is the product that sells the most?"],
            },
        ),
        ("explains_columns", {"columns": []}),
        ("understands_table", {"summary": "La tabla tiene una lista de los datos del negocio."}),
        ("uses_recommendations", {"recommendations": []}),
        ("avoids_forbidden", {"questions": ["¿Cuál es el dataset que más se vende?"]}),
    ],
)
def test_each_check_catches_its_problem(check: str, change: dict[str, Any]) -> None:
    failed = [name for name, ok in _grade(**change).items() if not ok]
    assert failed == [check]


def test_a_case_runs_from_csv_to_result() -> None:
    result = run_case(CASE, Fixed(json.dumps(GOOD)), LLMConfig())
    assert all(result.checks.values())
    assert result.attempts == 1


def test_a_failure_is_a_result_and_not_a_crash() -> None:
    result = run_case(CASE, Fixed(None), LLMConfig())
    assert (result.checks, result.error) == ({"answers": False}, "timeout")


def test_personal_data_of_the_cases_never_reaches_the_model() -> None:
    case = next(c for c in load_cases() if c.name == "datos_personales")
    provider = Fixed("x")
    run_case(case, provider, LLMConfig())
    assert provider.seen
    assert not any(secret in provider.seen for secret in case.never)


def test_score_counts_unanswered_cases_as_wrong() -> None:
    good = EvalResult(name="a", checks=dict.fromkeys("abcdef", True))
    failed = EvalResult(name="b", checks={"answers": False}, error="timeout")
    assert score([good, failed]) == 0.5
    assert score([]) == 0.0
