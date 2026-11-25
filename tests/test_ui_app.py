"""Tests of the Streamlit page, run headless against the real API."""

import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash

from dataguia.advisor.explain import Explanation
from dataguia.api.ai import AIStatus
from dataguia.api.client import ApiClient
from dataguia.api.main import create_app
from dataguia.i18n import get_translator
from dataguia.modeling.decisions import Action, DecisionRequest
from dataguia.settings import Locale, Settings, get_settings

APP_PATH = Path(__file__).resolve().parents[1] / "ui" / "app.py"
UNREACHABLE_URL = "http://127.0.0.1:9"
TIMEOUT = 60


def _point_ui_to(url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATAGUIA_API_BASE_URL", url)
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def restore_settings() -> Iterator[None]:
    yield
    get_settings.cache_clear()


@pytest.fixture
def api_url(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """A real API server on a free local port."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    app = create_app(Settings(data_dir=tmp_path))
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    url = f"http://127.0.0.1:{port}"
    _point_ui_to(url, monkeypatch)
    yield url
    server.should_exit = True
    thread.join(timeout=10)


def _t(key: str, locale: Locale = Locale.ES, **params: object) -> str:
    return get_translator().t(key, locale, **params)


def _choose_language(app: AppTest, locale: Locale) -> None:
    """AppTest can't reuse our format_func, so the option is picked by its position."""
    app.sidebar.selectbox[0].select_index(list(Locale).index(locale))


def _run(app: AppTest | None = None) -> AppTest:
    app = (app or AppTest.from_file(str(APP_PATH))).run(timeout=TIMEOUT)
    assert not app.exception
    return app


def _open_page(page: str, app: AppTest | None = None) -> AppTest:
    """Open a screen by its address. AppTest only knows how to switch file pages."""
    app = app or _run()
    _choose_language(app, Locale.ES)
    app._page_hash = calc_hash(page)
    return _run(app)


def _count_calls(monkeypatch: pytest.MonkeyPatch, *names: str) -> list[str]:
    """Record which API calls the page makes."""
    calls: list[str] = []
    for name in names:
        original = getattr(ApiClient, name)

        def spy(self: ApiClient, *args: object, _n: str = name, _o: Any = original) -> object:
            calls.append(_n)
            return _o(self, *args)

        monkeypatch.setattr(ApiClient, name, spy)
    return calls


def test_only_the_open_screen_asks_for_data(
    api_url: str, fixtures_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    ApiClient(api_url).upload("mi-empresa", "ventas.csv", content)
    calls = _count_calls(
        monkeypatch,
        "diagnose",
        "preview_table",
        "model_status",
        "advice",
        "ai_status",
        "list_audit",
    )
    app = _run()
    assert calls == ["diagnose"]
    calls.clear()
    _open_page("audit", app)
    assert calls == ["list_audit"]


def test_unreachable_api_shows_a_clear_message(monkeypatch: pytest.MonkeyPatch) -> None:
    _point_ui_to(UNREACHABLE_URL, monkeypatch)
    app = _run()
    assert app.title[0].value == _t("app.title")
    assert app.error[0].value == _t("health.api_down", url=UNREACHABLE_URL)


def test_switching_language_changes_texts(monkeypatch: pytest.MonkeyPatch) -> None:
    _point_ui_to(UNREACHABLE_URL, monkeypatch)
    app = _run()
    _choose_language(app, Locale.EN)
    _run(app)
    assert app.error[0].value == _t("health.api_down", Locale.EN, url=UNREACHABLE_URL)


def test_empty_company(api_url: str) -> None:
    app = _run()
    assert app.info[0].value == _t("upload.empty")


def test_cards_are_shown_in_both_languages(api_url: str, fixtures_dir: Path) -> None:
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    ApiClient(api_url).upload("mi-empresa", "ventas.csv", content)
    app = _run()
    assert app.metric[0].label == _t("score.label")
    assert any(_t("findings.duplicate_rows.title") in e.label for e in app.expander)
    _choose_language(app, Locale.EN)
    _run(app)
    title = _t("findings.duplicate_rows.title", Locale.EN)
    assert any(title in e.label for e in app.expander)


def test_accepting_a_card_and_building_the_clean_version(api_url: str, fixtures_dir: Path) -> None:
    client = ApiClient(api_url)
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    table = client.upload("mi-empresa", "ventas.csv", content).tables[0].id
    finding = next(
        c.finding.id
        for c in client.diagnose("mi-empresa", table).cards
        if c.finding.code == "duplicate_rows"
    )
    app = _run()
    app.button(key=f"accept_{table}_{finding}").click()
    _choose_language(app, Locale.ES)
    _run(app)
    decided = [c for c in client.diagnose("mi-empresa", table).cards if c.decision]
    assert [c.finding.id for c in decided] == [finding]
    app.button(key=f"build_{table}").click()
    _choose_language(app, Locale.ES)
    _run(app)
    assert any(m.label == _t("silver.rows") and m.value == "65" for m in app.metric)


def test_text_from_files_is_never_rendered_as_markdown(api_url: str) -> None:
    csv = "Precio ![x](https://evil.example/pixel),Nombre\n1.5,a\n2.5,b\n"
    ApiClient(api_url).upload("mi-empresa", "v.csv", csv.encode())
    app = _run()
    texts = [m.value for m in app.markdown] + [e.label for e in app.expander]
    assert any("evil" in text for text in texts)
    assert not any("![x](" in text for text in texts)


def test_advisor_explains_connections_and_recommendations(api_url: str) -> None:
    client = ApiClient(api_url)
    sales = "Fecha,SKU,Cantidad,Total\n15/03/2026,A01,1,5\n16/03/2026,A02,2,6\n"
    client.upload("mi-empresa", "ventas.csv", sales.encode())
    client.upload("mi-empresa", "inventario.csv", b"Cod_Art,Existencias\nA01,10\nA02,20\n")
    texts = [m.value for m in _open_page("advisor").markdown]
    assert any(_t("advice.sales_customers") in text for text in texts)
    assert any("inventario" in text and "ventas" in text for text in texts)


def test_without_ai_the_advisor_says_how_to_turn_it_on(api_url: str) -> None:
    ApiClient(api_url).upload("mi-empresa", "v.csv", b"Fecha,Total\n15/03/2026,5\n")
    assert _t("errors.ai_disabled") in [i.value for i in _open_page("advisor").info]


def test_text_written_by_the_ai_is_escaped(api_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    explanation = Explanation(
        summary="Mira ![x](y) esta tabla de ventas",
        columns=[],
        questions=["¿Qué [se vende](z) más?"],
        recommendations=[],
    )
    status = AIStatus(enabled=True, ready=True, model="m", problem=None)
    monkeypatch.setattr(ApiClient, "ai_status", lambda _: status)
    monkeypatch.setattr(ApiClient, "explain", lambda *_: explanation)
    ApiClient(api_url).upload("mi-empresa", "v.csv", b"Fecha,Total\n15/03/2026,5\n")
    app = _open_page("advisor")
    app.button(key="ai_button").click()
    _choose_language(app, Locale.ES)
    _run(app)
    texts = [m.value for m in app.markdown]
    assert any("esta tabla de ventas" in text for text in texts)
    assert not any("![x](" in text or "[se vende](" in text for text in texts)


def test_model_tab_from_connection_to_numbers(api_url: str, fixtures_dir: Path) -> None:
    client = ApiClient(api_url)
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    for table in client.upload("mi-empresa", "abarroteria.xlsx", content).tables:
        for card in client.diagnose("mi-empresa", table.id).cards:
            if card.finding.default_option:
                request = DecisionRequest(action=Action.ACCEPT)
                client.decide("mi-empresa", table.id, card.finding.id, request)
        client.build_silver("mi-empresa", table.id)
    app = _open_page("model")
    for key in ("rel_yes_0", "build_model"):
        app.button(key=key).click()
        _choose_language(app, Locale.ES)
        _run(app)
    metrics = {m.label: m.value for m in app.metric}
    assert metrics[_t("metrics.net_sales.name")] == "B/. 2,092.20"
    _choose_language(app, Locale.EN)
    _run(app)
    assert _t("metrics.net_sales.name", Locale.EN) in {m.label for m in app.metric}


def test_model_tab_says_what_is_missing(api_url: str) -> None:
    ApiClient(api_url).upload("mi-empresa", "v.csv", b"Fecha,SKU,Total\n15/03/2026,A1,5\n")
    app = _open_page("model")
    assert _t("model_problems.no_silver", table="v") in [e.value for e in app.error]
    assert app.button(key="build_model").disabled


def test_accepting_every_safe_card_at_once(api_url: str, fixtures_dir: Path) -> None:
    """Safe means recommended, without questions and without losing any value."""
    client = ApiClient(api_url)
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    table = client.upload("mi-empresa", "ventas.csv", content).tables[0].id
    app = _run()
    app.button(key=f"accept_safe_{table}").click()
    _choose_language(app, Locale.ES)
    _run(app)
    cards = client.diagnose("mi-empresa", table).cards
    accepted = {c.finding.code for c in cards if c.decision}
    assert {"duplicate_rows", "text_variants", "text_whitespace"} <= accepted
    for card in cards:
        option = card.finding.default_option
        is_safe = option is not None and not option.loses and not card.finding.needs_question
        assert (card.decision is not None) == is_safe
    # Nothing is applied until the user asks for the clean version.
    actions = [entry.action for entry in client.list_audit("mi-empresa")]
    assert "silver_built" not in actions


def test_currency_symbol_is_configurable(api_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATAGUIA_CURRENCY_SYMBOL", "US$")
    get_settings.cache_clear()
    client = ApiClient(api_url)
    table = client.upload("mi-empresa", "v.csv", b"Fecha,SKU,Total\n15/03/2026,A1,5\n").tables[0]
    for card in client.diagnose("mi-empresa", table.id).cards:
        if card.finding.default_option:
            request = DecisionRequest(action=Action.ACCEPT)
            client.decide("mi-empresa", table.id, card.finding.id, request)
    client.build_silver("mi-empresa", table.id)
    client.build_model("mi-empresa", None)
    assert "US$ 5.00" in {m.value for m in _open_page("model").metric}
