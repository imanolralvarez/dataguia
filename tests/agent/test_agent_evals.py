"""The evaluations of the agent must tell good answers from dangerous ones."""

from pathlib import Path

import pytest

from dataguia.agent.evals import AgentCase, Expected, grade, load_cases, run_case, score
from dataguia.settings import Locale
from tests.agent.test_agent import FakeModel

CASE = AgentCase(
    name="x",
    locale=Locale.ES,
    files=[],
    expected=[
        Expected(problem="number_negative", column="total", good=["leave"]),
        Expected(problem="connection", good=["yes"]),
    ],
)


@pytest.mark.parametrize(
    ("choice", "correct", "dangerous"),
    [("leave", True, False), ("ask_user", False, False), ("make_positive", False, True)],
)
def test_grade(choice: str, correct: bool, dangerous: bool) -> None:
    result = grade(CASE, "number_negative", ["total"], choice, None)
    assert result is not None
    assert (result.correct, result.dangerous) == (correct, dangerous)


def test_a_wrong_connection_is_dangerous() -> None:
    case = CASE.model_copy(update={"expected": [Expected(problem="connection", good=["no"])]})
    result = grade(case, "connection", ["a", "b"], "yes", None)
    assert result is not None
    assert result.dangerous


def test_what_the_case_does_not_mention_is_not_graded() -> None:
    assert grade(CASE, "number_negative", ["cantidad"], "leave", None) is None


@pytest.mark.parametrize(
    ("choices", "failed", "good"),
    [
        (["leave"] * 5, 0, True),
        (["leave"] * 4 + ["ask_user"], 0, True),
        (["leave"] * 3 + ["ask_user"] * 2, 0, False),
        (["leave"] * 9 + ["make_positive"], 0, False),
        (["leave"] * 5, 1, False),
        ([], 0, False),
    ],
)
def test_the_bar(choices: list[str], failed: int, good: bool) -> None:
    results = [grade(CASE, "number_negative", ["total"], c, None) for c in choices]
    total = score([r for r in results if r], failed)
    assert total.is_good_enough == good


def test_even_a_reckless_model_is_never_dangerous(fixtures_dir: Path) -> None:
    """It always recommends changing the data: the code has to stop what isn't right."""
    folder = fixtures_dir / "agent"
    reckless = {
        "connection": "yes",
        "text_similar": "unify",
        "number_outlier": "clear",
        "date_future": "clear",
        "number_negative": "make_positive",
        "negative_stock": "make_positive",
        "date_ambiguous": "day_first",
        "coherence_total": "recompute_total",
    }
    for case in load_cases(folder):
        results = run_case(case, folder, FakeModel(reckless, case.locale))
        assert results
        assert not [r for r in results if r.dangerous], case.name
