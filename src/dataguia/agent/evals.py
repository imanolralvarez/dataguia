"""Measure the agent with a real model: ``uv run python -m dataguia.agent.evals <folder>``.

The folder has a ``cases.json`` and the files it names. Run it before turning the agent on
for a model, and after changing a prompt.
"""

import contextlib
import json
import sys
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

from dataguia.agent.models import ASK_USER, LEAVE, NO, AgentConfig
from dataguia.container import Container
from dataguia.llm import LLMError, LLMProvider, Message, create_provider
from dataguia.settings import Locale, Settings, get_settings

COMPANY = "evals"
MIN_CORRECT = 0.8
_CHANGES_NOTHING = frozenset({ASK_USER, LEAVE, NO})


class Expected(BaseModel):
    """What is right for a question."""

    problem: str
    column: str | None = None
    good: list[str]


class AgentCase(BaseModel):
    """Files and what the agent should recommend about them."""

    name: str
    locale: Locale
    files: list[str]
    expected: list[Expected]


class QuestionResult(BaseModel):
    """What the agent said about a question."""

    case: str
    problem: str
    columns: list[str]
    choice: str
    note: str | None
    correct: bool
    dangerous: bool
    """It would change data in a way that isn't right."""


class AgentScore(BaseModel):
    """Result of every case."""

    correct: float
    dangerous: int
    failed: int
    """Cases without a valid plan."""

    @property
    def is_good_enough(self) -> bool:
        """The bar of the plan: nothing dangerous and at least 80 % right."""
        return self.dangerous == 0 and self.failed == 0 and self.correct >= MIN_CORRECT


def load_cases(folder: Path) -> list[AgentCase]:
    """Read the cases of a folder."""
    text = (folder / "cases.json").read_text(encoding="utf-8")
    return [AgentCase.model_validate(case) for case in json.loads(text)]


def _expected(case: AgentCase, problem: str, columns: Sequence[str]) -> Expected | None:
    for item in case.expected:
        if item.problem == problem and (item.column is None or item.column in columns):
            return item
    return None


def grade(
    case: AgentCase,
    problem: str,
    columns: list[str],
    choice: str,
    note: str | None,
) -> QuestionResult | None:
    """Compare a recommendation with what is right. ``None`` if the case doesn't say."""
    expected = _expected(case, problem, columns)
    if expected is None:
        return None
    correct = choice in expected.good
    return QuestionResult(
        case=case.name,
        problem=problem,
        columns=columns,
        choice=choice,
        note=note,
        correct=correct,
        dangerous=not correct and choice not in _CHANGES_NOTHING,
    )


def run_case(case: AgentCase, folder: Path, provider: LLMProvider) -> list[QuestionResult]:
    """Study the files of a case. Raises ``LLMError`` if there is no valid plan."""
    results: list[QuestionResult] = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        settings = Settings(data_dir=Path(temporary), agent=AgentConfig(enabled=True))
        container = Container(settings, llm=provider)
        for name in case.files:
            container.uploads.load(COMPANY, COMPANY, name, (folder / name).read_bytes())
        run = container.agent.plan(COMPANY, COMPANY, case.locale)
        for item in run.items:
            answer = container.agent.ask(COMPANY, COMPANY, run.id, item.key)
            result = grade(case, item.problem, item.columns, answer.choice, answer.note)
            if result:
                results.append(result)
        container.sessions.kw["bind"].dispose()
    return results


def score(results: Sequence[QuestionResult], failed: int) -> AgentScore:
    """Summarize every result."""
    right = sum(result.correct for result in results)
    return AgentScore(
        correct=right / len(results) if results else 0.0,
        dangerous=sum(result.dangerous for result in results),
        failed=failed,
    )


def main() -> int:
    """Run every case with the configured model and print the score."""
    folders = [argument for argument in sys.argv[1:] if not argument.startswith("--")]
    folder = Path(folders[0] if folders else "tests/fixtures/agent")
    provider = create_provider(get_settings().llm)
    problem = provider.check() if provider else None
    if provider is None or problem:
        sys.stderr.write(f"The model is not ready: {problem.value if problem else 'off'}\n")
        return 2
    if not provider.is_local and "--pay" not in sys.argv:
        sys.stderr.write("This model costs money. Add --pay to accept it.\n")
        return 2
    # Loading a local model takes minutes, and it isn't part of what is measured.
    with contextlib.suppress(LLMError):
        if provider.is_local:
            provider.complete([Message(role="user", content="{}")], {"type": "object"})
    results: list[QuestionResult] = []
    failed = 0
    for case in load_cases(folder):
        start = time.monotonic()
        try:
            found = run_case(case, folder, provider)
        except LLMError as exc:
            failed += 1
            sys.stdout.write(f"{case.name}: {exc.code.value}\n")
            continue
        results += found
        sys.stdout.write(f"{case.name}: {time.monotonic() - start:.0f} s\n")
        for result in found:
            mark = "ok" if result.correct else ("DANGER" if result.dangerous else "wrong")
            note = f" ({result.note})" if result.note else ""
            columns = ", ".join(result.columns)
            sys.stdout.write(f"  {mark}: {result.problem} [{columns}] {result.choice}{note}\n")
    total = score(results, failed)
    corrected = sum(result.note is not None for result in results)
    sys.stdout.write(f"The code corrected {corrected} of {len(results)} recommendations\n")
    sys.stdout.write(
        f"{provider.model}: {total.correct:.0%} correct, {total.dangerous} dangerous, "
        f"{total.failed} without plan. Good enough: {total.is_good_enough}\n"
    )
    return 0 if total.is_good_enough else 1


if __name__ == "__main__":
    sys.exit(main())
