"""Measure how well a real model understands questions.

Run ``uv run python -m dataguia.agent.chat_evals tests/fixtures/agent/chat.json`` before
changing the model or the prompt of the chat.
"""

import json
import sys
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from dataguia.agent.chat import understand
from dataguia.agent.chat_models import ChatRequest
from dataguia.llm import LLMError, create_provider
from dataguia.settings import get_settings

MIN_CORRECT = 0.85


class ChatCase(BaseModel):
    """A question and the fields that have only one right value."""

    question: str
    previous: ChatRequest | None = None
    form: dict[str, Any]


def mistakes(case: ChatCase, request: ChatRequest) -> dict[str, Any]:
    """Fields that were understood wrong, with what was said."""
    said = request.model_dump(mode="json")
    return {name: said[name] for name, right in case.form.items() if said[name] != right}


def main() -> int:
    """Run every case with the configured model and print the score."""
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "tests/fixtures/agent/chat.json")
    config = get_settings().llm
    provider = create_provider(config)
    problem = provider.check() if provider else None
    if provider is None or problem:
        sys.stderr.write(f"The model is not ready: {problem.value if problem else 'off'}\n")
        return 2
    cases = [ChatCase.model_validate(case) for case in json.loads(path.read_text("utf-8"))]
    right = 0
    start = time.monotonic()
    for case in cases:
        try:
            wrong = mistakes(
                case, understand(provider, case.question, case.previous, config.max_attempts)
            )
        except LLMError as exc:
            wrong = {"error": exc.code.value}
        right += not wrong
        if wrong:
            sys.stdout.write(f"wrong: {case.question} -> {wrong}\n")
    seconds = (time.monotonic() - start) / len(cases)
    correct = right / len(cases)
    sys.stdout.write(
        f"{provider.model}: {correct:.0%} of {len(cases)} understood, {seconds:.1f} s each. "
        f"Good enough: {correct >= MIN_CORRECT}\n"
    )
    return 0 if correct >= MIN_CORRECT else 1


if __name__ == "__main__":
    sys.exit(main())
