"""Two requests at the same time must never mix companies or break each other."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from dataguia.advisor.service import AdvisorService
from dataguia.container import Container
from dataguia.modeling import cleaning
from dataguia.settings import Settings

SALES = b"Fecha,Cliente,Total\n15/03/2026,Ana,5\n"
STOCK = b"SKU,Existencias\nA01,10\n"


@pytest.fixture
def container(tmp_path: Path) -> Container:
    container = Container(Settings(data_dir=tmp_path))
    container.uploads.load("uno", "ana", "v.csv", SALES)
    container.uploads.load("dos", "eva", "i.csv", STOCK)
    return container


def test_advice_is_never_mixed_between_companies(
    container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another request fills the cache right after ours does, before ours returns."""
    other = AdvisorService(
        container.uploads, container.cleaning, container.settings.advisor
    ).advise("dos")
    stored: dict[str, Any] = {"last": None}

    def set_last(_: AdvisorService, value: Any) -> None:
        stored["last"] = value if value is None else (("dos", ()), other)

    last = property(lambda _: stored["last"], set_last)
    monkeypatch.setattr(AdvisorService, "_last", last, raising=False)
    assert container.advisor.advise("uno").kinds == ["sales"]


def test_many_requests_at_once_keep_companies_apart(container: Container) -> None:
    def ask(company: str) -> tuple[str, list[str]]:
        return company, [kind.value for kind in container.advisor.advise(company).kinds]

    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(ask, ["uno", "dos"] * 40))
    assert {a[0]: a[1] for a in answers} == {"uno": ["sales"], "dos": ["inventory"]}
    assert all(kinds == (["sales"] if c == "uno" else ["inventory"]) for c, kinds in answers)


def test_reports_survive_being_evicted_while_in_use(
    container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cleaning, "MAX_CACHED_REPORTS", 0)
    (table,) = container.uploads.list_tables("uno")
    assert container.cleaning.diagnose("uno", table.id).row_count == 1
