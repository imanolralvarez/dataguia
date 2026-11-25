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
from dataguia.api.client import ApiClient, ApiError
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
    assert calls == ["model_status"]
    calls.clear()
    _open_page("tables", app)
    assert calls == ["diagnose"]
    calls.clear()
    _open_page("audit", app)
    assert calls == ["list_audit"]


def test_unreachable_api_shows_a_clear_message(monkeypatch: pytest.MonkeyPatch) -> None:
    _point_ui_to(UNREACHABLE_URL, monkeypatch)
    app = _run()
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
    app = _open_page("tables")
    assert app.metric[0].label == _t("score.label")
    assert any(_t("findings.duplicate_rows.title") in e.label for e in app.expander)
    _choose_language(app, Locale.EN)
    _run(app)
    title = _t("findings.duplicate_rows.title", Locale.EN)
    assert any(title in e.label for e in app.expander)


def test_text_from_files_is_never_rendered_as_markdown(api_url: str) -> None:
    csv = "Precio ![x](https://evil.example/pixel),Nombre\n1.5,a\n2.5,b\n"
    ApiClient(api_url).upload("mi-empresa", "v.csv", csv.encode())
    for page in ("tables", "review"):
        app = _open_page(page)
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


def test_accepting_every_safe_card_at_once(api_url: str, fixtures_dir: Path) -> None:
    """Safe means recommended, without questions and without losing any value."""
    client = ApiClient(api_url)
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    table = client.upload("mi-empresa", "ventas.csv", content).tables[0].id
    app = _open_page("tables")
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
    client.apply("mi-empresa", client.review("mi-empresa").token, None)
    assert "US$ 5.00" in {m.value for m in _open_page("numbers").metric}


# ---------------------------------------------------------------- the three steps


def _click(app: AppTest, key: str, locale: Locale = Locale.ES) -> AppTest:
    app.button(key=key).click()
    _choose_language(app, locale)
    return _run(app)


def _drop_files(app: AppTest, *files: tuple[str, bytes]) -> AppTest:
    app.file_uploader[0].set_value([(name, content, "") for name, content in files])
    _choose_language(app, Locale.ES)
    return _run(app)


def _title(app: AppTest, step: str, number: int, locale: Locale = Locale.ES) -> bool:
    title = _t("steps.title", locale, number=number, total=3, name=_t(f"steps.{step}", locale))
    return app.title[0].value == title


def test_from_upload_to_numbers_in_five_actions(api_url: str, fixtures_dir: Path) -> None:
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    app = _run()
    assert _title(app, "upload", 1)
    _drop_files(app, ("abarroteria.xlsx", content))
    assert _title(app, "review", 2)
    actions = ["drop the file"]
    for key in ("accept_ready", "review_yes", "stock_upload_day"):
        _click(app, key)
        actions.append(key)
    client = ApiClient(api_url)
    audit = {entry.action for entry in client.list_audit("mi-empresa")}
    assert not audit & {"silver_built", "gold_built"}
    _click(app, "apply")
    actions.append("apply")
    assert _title(app, "numbers", 3)
    metrics = {m.label: m.value for m in app.metric}
    assert metrics[_t("metrics.net_sales.name")] == "B/. 2,092.20"
    assert len(actions) == 5
    _choose_language(app, Locale.EN)
    _run(app)
    assert _title(app, "numbers", 3, Locale.EN)
    assert _t("metrics.net_sales.name", Locale.EN) in {m.label for m in app.metric}


def test_review_is_shown_in_both_languages(api_url: str, fixtures_dir: Path) -> None:
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    ApiClient(api_url).upload("mi-empresa", "ventas.csv", content)
    app = _open_page("review")
    for locale in (Locale.ES, Locale.EN):
        _choose_language(app, locale)
        _run(app)
        assert _title(app, "review", 2, locale)
        line = _t("groups.drop_duplicates", locale)
        assert any(line in m.value for m in app.markdown)


def test_one_question_at_a_time_and_later_means_unchanged(api_url: str, fixtures_dir: Path) -> None:
    client = ApiClient(api_url)
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    client.upload("mi-empresa", "ventas.csv", content)
    app = _open_page("review")
    seen = []
    while later := [b.key for b in app.button if b.key and b.key.startswith("later_")]:
        assert len(later) == 1
        seen += later
        _click(app, later[0])
    assert len(seen) == len(set(seen)) > 1
    assert _t("review.questions_later", count=len(seen)) in [i.value for i in app.info]
    assert not any(c.decision for c in client.review("mi-empresa").tables[0].cards)
    _click(app, "see_again")
    assert any(b.key == seen[0] for b in app.button)


def test_answering_and_undoing_in_the_summary(api_url: str, fixtures_dir: Path) -> None:
    client = ApiClient(api_url)
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    client.upload("mi-empresa", "ventas.csv", content)
    app = _open_page("review")
    key = next(b.key for b in app.button if b.key and b.key.startswith("answer_"))
    _click(app, key)
    ((decided,),) = [[c for c in client.review("mi-empresa").tables[0].cards if c.decision]]
    assert decided.finding.id in key
    undo = next(b.key for b in app.button if b.key and b.key.startswith("undo_"))
    _click(app, undo)
    assert not any(c.decision for c in client.review("mi-empresa").tables[0].cards)


def test_leaving_a_finding_as_it_is_counts_as_an_answer(api_url: str, fixtures_dir: Path) -> None:
    client = ApiClient(api_url)
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    client.upload("mi-empresa", "ventas.csv", content)
    app = _open_page("review")
    _click(app, next(b.key for b in app.button if b.key and b.key.startswith("leave_")))
    (decided,) = [c for c in client.review("mi-empresa").tables[0].cards if c.decision]
    assert decided.decision is not None
    assert decided.decision.action is Action.IGNORE
    assert _t("review.ignored", count=1) in [c.value for c in app.caption]


def test_a_bad_file_does_not_stop_the_others(api_url: str) -> None:
    app = _run()
    _drop_files(app, ("malo.csv", b""), ("ventas.csv", b"Fecha,Total\n15/03/2026,5\n"))
    assert _title(app, "upload", 1)
    assert any(_t("errors.empty_file") in e.value for e in app.error)
    assert [t.name for t in ApiClient(api_url).list_tables("mi-empresa")] == ["ventas"]
    # Drawing the screen again must not read the files again.
    _choose_language(app, Locale.ES)
    _run(app)
    assert len(ApiClient(api_url).list_tables("mi-empresa")) == 1


def test_who_has_numbers_starts_there_only_once(api_url: str) -> None:
    client = ApiClient(api_url)
    sales = b"Fecha,SKU,Total\n15/03/2026,A1,5\n"
    table = client.upload("mi-empresa", "v.csv", sales).tables[0]
    for card in client.diagnose("mi-empresa", table.id).cards:
        request = DecisionRequest(action=Action.ACCEPT)
        client.decide("mi-empresa", table.id, card.finding.id, request)
    client.apply("mi-empresa", client.review("mi-empresa").token, None)
    app = _run()
    assert _title(app, "numbers", 3)
    _open_page("", app)
    assert _title(app, "upload", 1)


def test_numbers_say_what_is_missing(api_url: str) -> None:
    ApiClient(api_url).upload("mi-empresa", "v.csv", b"Fecha,SKU,Total\n15/03/2026,A1,5\n")
    app = _open_page("numbers")
    assert _t("numbers.none") in [i.value for i in app.info]
    assert _t("model_problems.no_silver", table="v") in [e.value for e in app.error]


def test_similar_cards_are_one_line(api_url: str, fixtures_dir: Path) -> None:
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    ApiClient(api_url).upload("mi-empresa", "abarroteria.xlsx", content)
    app = _open_page("review")
    lines = [m.value for m in app.markdown if _t("groups.convert") in m.value]
    sales = [line for line in lines if "ventas" in line]
    assert len(sales) == 1
    for column in ("Fecha", "Total", "Cant"):
        assert column in sales[0]
    # Undoing the line in the summary undoes all its cards.
    _click(app, "accept_ready")
    client = ApiClient(api_url)
    before = [c for t in client.review("mi-empresa").tables for c in t.cards if c.decision]
    for key in [b.key for b in app.button if b.key and b.key.startswith("undo_")]:
        _click(app, key)
    after = [c for t in client.review("mi-empresa").tables for c in t.cards if c.decision]
    assert len(before) > 8
    assert after == []


def test_undo_from_the_numbers(api_url: str) -> None:
    client = ApiClient(api_url)
    table = client.upload("mi-empresa", "v.csv", b"Fecha,SKU,Total\n15/03/2026,A1,5\n").tables[0]
    for card in client.diagnose("mi-empresa", table.id).cards:
        request = DecisionRequest(action=Action.ACCEPT)
        client.decide("mi-empresa", table.id, card.finding.id, request)
    app = _open_page("review")
    _click(app, "apply")
    assert _title(app, "numbers", 3)
    _click(_open_page("numbers", app), "undo_apply")
    assert _t("numbers.none") in [i.value for i in app.info]
    assert not any(b.key == "undo_apply" for b in app.button)


def test_a_change_in_another_window_stops_the_apply(api_url: str) -> None:
    client = ApiClient(api_url)
    table = client.upload("mi-empresa", "v.csv", b"Fecha,SKU,Total\n15/03/2026,A1,5\n").tables[0]
    app = _open_page("review")
    stale = client.review("mi-empresa")
    card = client.diagnose("mi-empresa", table.id).cards[0]
    request = DecisionRequest(action=Action.ACCEPT)
    client.decide("mi-empresa", table.id, card.finding.id, request)
    with pytest.raises(ApiError, match="review_changed"):
        client.apply("mi-empresa", stale.token, None)
    assert _title(app, "review", 2)
