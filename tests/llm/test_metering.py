"""What leaves this computer is limited, written down and without personal data."""

import datetime as dt
from pathlib import Path
from typing import Any

import pytest

from dataguia.container import Container
from dataguia.llm import LLMConfig, LLMError, LLMErrorCode
from dataguia.settings import Locale, Settings
from dataguia.storage.metadata import AuditEntry
from tests.advisor.test_explain import CSV, FakeProvider, _answer


class Remote(FakeProvider):
    """The same provider, but outside this computer."""

    is_local = False


def _container(tmp_path: Path, provider: FakeProvider, limit: int = 2) -> tuple[Container, str]:
    config = LLMConfig(max_attempts=2, max_calls_per_day=limit)
    container = Container(Settings(data_dir=tmp_path, llm=config), llm=provider)
    tables = {}
    for company in ("acme", "otra"):
        info = container.uploads.load(company, "ana", "ventas.csv", CSV.encode()).tables[0]
        tables[company] = info.id
    container.tables = tables  # type: ignore[attr-defined]
    return container, tables["acme"]


def _explain(container: Container, company: str = "acme", **changes: Any) -> Any:
    table = container.tables[company]  # type: ignore[attr-defined]
    options: dict[str, Any] = {"locale": Locale.ES, "mask_sensitive": True, **changes}
    return container.explainer.explain(company, "ana", table, **options)


def _actions(container: Container, company: str = "acme") -> list[str]:
    return [e.action for e in container.audit.list(company) if e.action.startswith("ai_")]


def test_the_daily_limit_stops_before_sending(tmp_path: Path) -> None:
    provider = Remote(_answer(), _answer(), _answer())
    container, _ = _container(tmp_path, provider)
    _explain(container)
    _explain(container)
    with pytest.raises(LLMError) as error:
        _explain(container)
    assert error.value.code is LLMErrorCode.DAILY_LIMIT
    assert len(provider.asked) == 2


def test_retries_count_too(tmp_path: Path) -> None:
    provider = Remote("not json", _answer(), _answer())
    container, _ = _container(tmp_path, provider)
    _explain(container)
    with pytest.raises(LLMError) as error:
        _explain(container)
    assert error.value.code is LLMErrorCode.DAILY_LIMIT


def test_a_failed_call_counts_too(tmp_path: Path) -> None:
    provider = Remote(LLMError(LLMErrorCode.TIMEOUT), _answer())
    container, _ = _container(tmp_path, provider, limit=1)
    with pytest.raises(LLMError):
        _explain(container)
    with pytest.raises(LLMError) as error:
        _explain(container)
    assert error.value.code is LLMErrorCode.DAILY_LIMIT


def test_each_company_has_its_own_limit(tmp_path: Path) -> None:
    container, _ = _container(tmp_path, Remote(_answer(), _answer()), limit=1)
    _explain(container)
    assert _explain(container, "otra")


def test_yesterday_does_not_count(tmp_path: Path) -> None:
    container, _ = _container(tmp_path, Remote(_answer()), limit=1)
    with container.sessions.begin() as session:
        yesterday = dt.datetime.now(dt.UTC) - dt.timedelta(days=1)
        session.add(
            AuditEntry(
                company_id="acme", user="ana", action="ai_called", detail={}, created_at=yesterday
            )
        )
    assert _explain(container)


def test_every_call_is_written_down_with_its_tokens(tmp_path: Path) -> None:
    container, _ = _container(tmp_path, Remote(_answer()))
    _explain(container)
    assert _actions(container) == ["ai_called", "ai_answered", "ai_explained"]
    entries = {e.action: e for e in container.audit.list("acme")}
    assert entries["ai_called"].detail == {"provider": "fake", "model": "test"}
    assert set(entries["ai_answered"].detail) == {"model", "input_tokens", "output_tokens"}


def test_a_local_model_has_no_limit(tmp_path: Path) -> None:
    container, _ = _container(tmp_path, FakeProvider(_answer(), _answer()), limit=1)
    _explain(container)
    assert _explain(container)
    assert _actions(container) == ["ai_explained", "ai_explained"]


def test_personal_data_is_always_hidden_outside(tmp_path: Path) -> None:
    provider = Remote(_answer())
    container, _ = _container(tmp_path, provider)
    _explain(container, mask_sensitive=False)
    assert "Persona" not in provider.asked[0][1].content
    entry = next(e for e in container.audit.list("acme") if e.action == "ai_explained")
    assert entry.detail["mask_sensitive"] is True


def test_at_home_the_user_still_chooses(tmp_path: Path) -> None:
    provider = FakeProvider(_answer())
    container, _ = _container(tmp_path, provider)
    _explain(container, mask_sensitive=False)
    assert "Persona" in provider.asked[0][1].content


def test_the_agent_is_limited_too(tmp_path: Path, fixtures_dir: Path) -> None:
    from tests.agent.test_agent import FakeModel

    model = FakeModel()
    model.is_local = False
    container, _ = _container(tmp_path, model, limit=2)  # type: ignore[arg-type]
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    container.uploads.load("acme", "ana", "a.xlsx", content)
    run = container.agent.plan("acme", "ana", Locale.ES)
    container.agent.ask("acme", "ana", run.id, run.items[0].key)
    with pytest.raises(LLMError) as error:
        container.agent.ask("acme", "ana", run.id, run.items[1].key)
    assert error.value.code is LLMErrorCode.DAILY_LIMIT
