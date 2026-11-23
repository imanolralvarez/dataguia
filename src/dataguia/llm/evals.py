"""Measure the advisor with a real model: ``uv run python -m dataguia.llm.evals``.

Run it before and after changing a prompt or a model, and compare the two scores.
"""

import datetime as dt
import json
import sys
import time
from collections.abc import Sequence
from importlib import resources

from pydantic import BaseModel, ValidationError

from dataguia.advisor.explain import Explanation, build_check, build_messages
from dataguia.advisor.models import AdvisorTable
from dataguia.advisor.recommendations import recommend
from dataguia.ingestion import IngestionLimits, read_file
from dataguia.llm.config import LLMConfig
from dataguia.llm.context import build_payload
from dataguia.llm.ollama import OllamaProvider
from dataguia.llm.provider import LLMError, LLMProvider
from dataguia.llm.structured import ask_structured
from dataguia.profiling.values import normalize_text
from dataguia.settings import Locale, get_settings
from dataguia.validation import ValidationConfig, validate_table

# Very common words that tell the two languages apart.
_WORDS = {
    Locale.ES: {"de", "la", "que", "el", "los", "cada", "una", "por", "cuanto"},
    Locale.EN: {"the", "of", "and", "each", "which", "what", "how", "is", "you"},
}


class EvalCase(BaseModel):
    """A sample table and what a good explanation must do."""

    name: str
    csv: list[str]
    locale: Locale
    explains: list[str]
    """Columns it must explain."""
    mentions_any: list[str]
    """The summary must have at least one of these words."""
    never: list[str]
    """Words that can't appear anywhere."""


class EvalResult(BaseModel):
    """Result of a case: each check and whether it passed."""

    name: str
    checks: dict[str, bool]
    error: str | None = None
    attempts: int = 0
    seconds: float = 0.0


def load_cases() -> list[EvalCase]:
    """Read the packaged cases."""
    path = resources.files("dataguia.dictionaries").joinpath("eval_cases.json")
    return [EvalCase.model_validate(c) for c in json.loads(path.read_text(encoding="utf-8"))]


def _is_language(text: str, locale: Locale) -> bool:
    words = set(normalize_text(text).split())
    other = Locale.EN if locale is Locale.ES else Locale.ES
    return len(words & _WORDS[locale]) > len(words & _WORDS[other])


def grade(case: EvalCase, answer: Explanation, allowed: Sequence[str]) -> dict[str, bool]:
    """Check one answer."""
    everything = normalize_text(answer.model_dump_json())
    summary = normalize_text(answer.summary)
    explained = {column.name for column in answer.columns}
    return {
        "language": _is_language(" ".join([answer.summary, *answer.questions]), case.locale),
        "explains_columns": set(case.explains) <= explained,
        "understands_table": any(normalize_text(w) in summary for w in case.mentions_any),
        "uses_recommendations": bool(answer.recommendations) == bool(allowed),
        "avoids_forbidden": not any(normalize_text(w) in everything for w in case.never),
    }


def run_case(case: EvalCase, provider: LLMProvider, config: LLMConfig) -> EvalResult:
    """Explain the sample table and grade the answer."""
    content = "\n".join(case.csv).encode()
    (raw,) = read_file(f"{case.name}.csv", content, IngestionLimits())
    data = {c.technical: [row[i] for row in raw.rows] for i, c in enumerate(raw.columns)}
    report = validate_table(
        raw.columns, data, raw.row_numbers, ValidationConfig(), dt.date(2026, 11, 23)
    )
    payload = build_payload(case.name, report, data, config, mask_sensitive=True)
    table = AdvisorTable(case.name, case.name, report.kind.kind, report.columns, data)
    allowed = [item.kind for item in recommend([table])]
    start = time.monotonic()
    try:
        answer = ask_structured(
            provider,
            build_messages(payload, allowed, case.locale),
            Explanation,
            config.max_attempts,
            build_check(payload, allowed),
        )
    except LLMError as exc:
        return EvalResult(name=case.name, checks={"answers": False}, error=exc.code.value)
    return EvalResult(
        name=case.name,
        checks={"answers": True, **grade(case, answer.value, allowed)},
        attempts=answer.attempts,
        seconds=round(time.monotonic() - start, 1),
    )


def score(results: Sequence[EvalResult]) -> float:
    """Share of checks that passed. A case without answer fails every check."""
    per_case = max((len(r.checks) for r in results), default=0)
    passed = sum(sum(r.checks.values()) for r in results)
    return passed / (per_case * len(results)) if per_case else 0.0


def main() -> int:
    """Run every case with Ollama and print the score."""
    try:
        config = get_settings().llm
    except ValidationError as exc:
        sys.stderr.write(f"{exc}\n")
        return 2
    provider = OllamaProvider(config)
    problem = provider.check()
    if problem:
        sys.stderr.write(f"Ollama is not ready: {problem.value} (model {config.model})\n")
        return 2
    results = [run_case(case, provider, config) for case in load_cases()]
    for result in results:
        failed = [name for name, ok in result.checks.items() if not ok]
        status = "ok" if not failed else f"failed: {', '.join(failed)}"
        detail = f"{result.attempts} attempt(s), {result.seconds} s"
        sys.stdout.write(f"{result.name}: {status} ({result.error or detail})\n")
    sys.stdout.write(f"{config.model}: {score(results):.0%}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
