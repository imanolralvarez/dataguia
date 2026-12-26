"""Tests of the Streamlit page, run headless against the real API."""

import datetime as dt
import json
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from fastapi import FastAPI
from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash

from dataguia.advisor.explain import Explanation
from dataguia.api.ai import AIStatus
from dataguia.api.client import ApiClient, ApiError
from dataguia.api.main import create_app
from dataguia.bi.compare import month_change
from dataguia.i18n import get_translator
from dataguia.llm.config import LLMConfig
from dataguia.modeling.decisions import Action, DecisionRequest
from dataguia.modeling.gold_models import RelationRequest
from dataguia.regional import local_day
from dataguia.settings import DemoConfig, Locale, Settings, get_settings
from dataguia.storage.demo import is_demo
from tests.agent.test_agent import FakeModel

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


@contextmanager
def _serve(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """A real API server on a free local port."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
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


@pytest.fixture
def api_url(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    with _serve(create_app(Settings(data_dir=tmp_path)), monkeypatch) as url:
        yield url


@pytest.fixture
def model() -> FakeModel:
    return FakeModel({"connection": "yes", "coherence_total": "recompute_total"})


@pytest.fixture
def ai_url(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, model: FakeModel) -> Iterator[str]:
    with _serve(create_app(Settings(data_dir=tmp_path), llm=model), monkeypatch) as url:
        yield url


def _t(key: str, locale: Locale = Locale.ES, **params: object) -> str:
    return get_translator().t(key, locale, **params)


def _choose_language(app: AppTest, locale: Locale) -> None:
    """AppTest can't reuse our format_func, so the option is picked by its position."""
    app.sidebar.selectbox[0].select_index(list(Locale).index(locale))


def _unexpected(app: AppTest) -> list[str]:
    """Errors the screen caught so nobody sees a traceback: in tests they still fail."""
    messages = {_t("errors.unexpected", locale) for locale in Locale}
    return [e.value for e in app.error if e.value in messages]


def _run(app: AppTest | None = None) -> AppTest:
    app = (app or AppTest.from_file(str(APP_PATH))).run(timeout=TIMEOUT)
    assert not app.exception
    assert not _unexpected(app), [c.value for c in app.code]
    return app


def test_an_unexpected_error_shows_a_clear_message(
    api_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(self: ApiClient, company: str) -> list[Any]:
        raise RuntimeError("boom")

    monkeypatch.setattr(ApiClient, "list_audit", broken)
    app = AppTest.from_file(str(APP_PATH)).run(timeout=TIMEOUT)
    _choose_language(app, Locale.ES)
    app._page_hash = calc_hash("audit")
    app.run(timeout=TIMEOUT)
    assert not app.exception
    assert _unexpected(app)
    assert "RuntimeError: boom" in [c.value for c in app.code]
    # The other screens keep working.
    _choose_language(app, Locale.ES)
    app._page_hash = calc_hash("upload")
    assert not _unexpected(app.run(timeout=TIMEOUT))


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


def test_empty_company_sees_how_it_works_and_can_try_a_sample(api_url: str) -> None:
    app = _run()
    texts = " ".join(m.value for m in app.markdown)
    for step in ("upload", "review", "numbers"):
        assert _t(f"upload.how_{step}_title") in texts
    _click(app, "try_sample")
    assert _title(app, "review", 2)
    names = {t.sheet for t in ApiClient(api_url).list_tables("mi-empresa")}
    assert names == {"Ventas", "Inventario"}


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


def test_the_advisor_knows_what_you_answered(api_url: str, fixtures_dir: Path) -> None:
    client = ApiClient(api_url)
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    client.upload("mi-empresa", "abarroteria.xlsx", content)
    doubt, confirmed = _t("advisor.doubt"), _t("advisor.you_confirmed")
    before = sum(doubt in w.value for w in _open_page("advisor").warning)
    assert before
    relation = client.review("mi-empresa").relations[0].relation
    client.decide_relation(
        "mi-empresa",
        RelationRequest(
            left_table=relation.left_table,
            left_column=relation.left_column,
            right_table=relation.right_table,
            right_column=relation.right_column,
            accepted=True,
        ),
    )
    app = _open_page("advisor")
    assert any(confirmed in s.value for s in app.success)
    assert sum(doubt in w.value for w in app.warning) == before - 1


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
    status = AIStatus(enabled=True, ready=True, provider="ollama", model="m", problem=None)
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


def test_an_old_excel_says_how_to_fix_it(api_url: str) -> None:
    app = _drop_files(_run(), ("caja.xls", b"\xd0\xcf\x11\xe0"))
    assert any(_t("errors.legacy_excel") in error.value for error in app.error)


def _asked(app: AppTest) -> str | None:
    """Key of the question on screen, if there is one."""
    found = [b.key for b in app.button if b.key and b.key.startswith("unsure_")]
    assert len(found) <= 1
    return found[0].removeprefix("unsure_") if found else None


def _answer(app: AppTest, choice: str) -> AppTest:
    """Press an answer of the question on screen."""
    return _click(app, f"answer_{_asked(app)}_{choice}")


def test_from_upload_to_numbers_in_five_actions(api_url: str, fixtures_dir: Path) -> None:
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    app = _run()
    assert _title(app, "upload", 1)
    _drop_files(app, ("abarroteria.xlsx", content))
    assert _title(app, "review", 2)
    actions = ["drop the file"]
    _answer(app, "yes")
    actions.append("say that the two tables go together")
    _answer(app, "upload_day")
    actions.append("say what day the stock is from")
    _click(app, "skip")
    actions.append("skip what only the owner knows")
    client = ApiClient(api_url)
    audit = {entry.action for entry in client.list_audit("mi-empresa")}
    assert not audit & {"silver_built", "gold_built"}
    _click(app, "approve")
    actions.append("approve")
    assert _title(app, "numbers", 3)
    metrics = {m.label: m.value for m in app.metric}
    assert metrics[_t("metrics.net_sales.name")] == "B/. 2,092.20"
    # Net sales says how the last month went against the one before.
    net = next(m for m in app.metric if m.label == _t("metrics.net_sales.name"))
    months = next(
        c for c in client.model_status("mi-empresa").current.charts if c.id == "sales_by_month"
    )
    # A month still going on is compared by its daily pace; a past one, by its total.
    expected = month_change(months, local_day(timezone=get_settings().validation.timezone))
    assert expected is not None
    assert net.delta == f"{expected.ratio:+.0%}"
    # The card adds up three months and the arrow compares two: the page says so.
    last, before = (
        f"{_t(f'months.{month[5:]}')} {month[:4]}" for month in (expected.month, expected.before)
    )
    note = _t("numbers.all_months", last=last, month=before)
    assert note in [c.value for c in app.caption]
    # The one-page report for the client too.
    assert any(_t("numbers.brief_download") in str(e.proto) for e in app.get("download_button"))
    # The Excel report is offered next to the numbers.
    assert any(_t("numbers.download") in str(e.proto) for e in app.get("download_button"))
    assert len(actions) == 5
    _choose_language(app, Locale.EN)
    _run(app)
    assert _title(app, "numbers", 3, Locale.EN)
    assert _t("metrics.net_sales.name", Locale.EN) in {m.label for m in app.metric}


def test_the_log_is_in_the_business_hour_and_in_words(
    api_url: str, fixtures_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    client = ApiClient(api_url)
    table_id = client.upload("mi-empresa", "ventas.csv", content).tables[0].id
    cards = client.diagnose("mi-empresa", table_id).cards
    # Every kind of decision, also those whose name needs details, such as a conversion.
    for each in [c for c in cards if c.finding.default_option]:
        client.decide(
            "mi-empresa", table_id, each.finding.id, DecisionRequest(action=Action.ACCEPT)
        )
    assert any(c.finding.code == "type_conversion" for c in cards if c.finding.default_option)
    evening = dt.datetime(2026, 11, 29, 4, 30, tzinfo=dt.UTC)
    original = ApiClient.list_audit

    def at_evening(self: ApiClient, company: str) -> list[Any]:
        return [
            entry.model_copy(update={"created_at": evening}) for entry in original(self, company)
        ]

    monkeypatch.setattr(ApiClient, "list_audit", at_evening)
    table = _open_page("audit").dataframe[0].value
    row = table.iloc[0]
    # 04:30 in UTC is 23:30 of the day before in Panama.
    assert row[_t("audit_view.when")] == "28/11/2026 23:30"
    detail = row[_t("audit_view.detail")]
    assert detail.startswith(f"{_t('audit_keys.file')}: ventas.csv")
    assert f"{_t('audit_keys.rows')}: " in detail
    assert "{" not in detail and "'" not in detail
    decisions = [d for d in table[_t("audit_view.detail")] if _t("audit_keys.finding") in d]
    assert decisions
    names = {_t(f"rule_names.{c.finding.code}") for c in cards}
    label = f"{_t('audit_keys.finding')}: "
    for line in decisions:
        assert line.split(label)[1].split(" · ")[0] in names
        assert f"{_t('audit_keys.decision')}: {_t('audit_decisions.accept')}" in line
    assert "None" not in list(table["SQL"])


def _scrolls_up(app: AppTest) -> bool:
    return any(
        getattr(node, "type", "") == "html" and "scrollTo(0, 0)" in str(node.proto)
        for node in app.main
    )


def test_a_new_screen_starts_at_its_top(api_url: str) -> None:
    """Streamlit keeps the scroll of the screen before, which hid the net sales."""
    app = _run()
    assert _scrolls_up(app)
    _choose_language(app, Locale.ES)
    assert not _scrolls_up(_run(app))
    assert _scrolls_up(_open_page("numbers", app))


def test_tables_go_by_the_name_the_owner_gave_them(api_url: str, fixtures_dir: Path) -> None:
    """A sheet is called by its name, as in Excel, not by our internal name."""
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    ApiClient(api_url).upload("mi-empresa", "abarroteria_realista.xlsx", content)
    app = _open_page("review")
    texts = " ".join(m.value for m in app.markdown)
    assert "abarroteria\\_realista" not in texts
    assert "abarroteria_realista" not in texts
    assert "Ventas" in texts
    assert "Inventario" in texts
    # Columns too: as written in Excel, not our internal names.
    assert "«Cód. Art.» de Ventas" in texts or r"«Cód\. Art\.» de Ventas" in texts
    assert r"cod\_art" not in texts


@pytest.mark.parametrize(
    ("sheets", "expected"),
    [
        ((("ventas", "Ventas"), ("inv", "Inventario")), ["Ventas", "Inventario"]),
        ((("a_hoja1", "Hoja1"),), ["a_hoja1"]),
        ((("a_ventas", "Ventas"), ("b_ventas", "Ventas")), ["a_ventas", "b_ventas"]),
        ((("ventas", None),), ["ventas"]),
    ],
)
def test_which_name_is_shown(
    sheets: tuple[tuple[str, str | None], ...], expected: list[str]
) -> None:
    import sys

    sys.path.insert(0, str(APP_PATH.parent))
    from texts import table_labels

    assert [table_labels(sheets).get(name, name) for name, _ in sheets] == expected


def test_a_wrong_total_comes_with_its_row_and_a_suggestion(
    api_url: str, fixtures_dir: Path
) -> None:
    """No AI here: the file itself says that the total is the odd one."""
    client = ApiClient(api_url)
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    client.upload("mi-empresa", "abarroteria_realista.xlsx", content)
    app = _open_page("review")
    titles = []
    wrong_total = _t("asks.coherence_total.question", affected=1)
    for _ in range(12):
        if _asked(app) is None:
            break
        titles.append(next(m.value for m in app.markdown if m.value.startswith("#### ")))
        if wrong_total in titles[-1]:
            row = app.dataframe[0].value
            assert {"Cant.", "Total", _t("review.expected")} <= set(row.columns)
            choice = _t("asks.coherence_total.recompute_total")
            text = _t("review.suggested", choice=choice)
            assert any(text in m.value for m in app.markdown)
        _click(app, f"unsure_{_asked(app)}")
    assert any(wrong_total in title for title in titles)
    # That same total is also unusual, but nobody is asked twice about one number.
    assert not any(_t("asks.number_outlier.question", affected=1) in title for title in titles)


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


def test_one_question_at_a_time_and_not_knowing_changes_nothing(
    api_url: str, fixtures_dir: Path
) -> None:
    client = ApiClient(api_url)
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    client.upload("mi-empresa", "ventas.csv", content)
    app = _open_page("review")
    seen = []
    while key := _asked(app):
        # One thing to do: the approval only comes when there is nothing left to ask.
        assert not any(b.key == "approve" for b in app.button)
        seen.append(key)
        _click(app, f"unsure_{key}")
    assert len(seen) == len(set(seen)) > 1
    assert any(_t("review.skipped", count=len(seen)) in m.value for m in app.markdown)
    assert not any(c.decision for c in client.review("mi-empresa").tables[0].cards)
    _click(app, "answer_now")
    assert _asked(app) == seen[0]


def test_answering_and_changing_the_answer(api_url: str, fixtures_dir: Path) -> None:
    client = ApiClient(api_url)
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    client.upload("mi-empresa", "ventas.csv", content)
    app = _open_page("review")
    asked = str(_asked(app))
    key = next(b.key for b in app.button if b.key and b.key.startswith(f"answer_{asked}_"))
    _click(app, key)
    (decided,) = [c for c in client.review("mi-empresa").tables[0].cards if c.decision]
    assert decided.finding.id in key
    _click(app, "skip")
    _click(app, next(b.key for b in app.button if b.key and b.key.startswith("undo_")))
    assert not any(c.decision for c in client.review("mi-empresa").tables[0].cards)


def _with_tax(month: int) -> bytes:
    """A register without a subtotal: the total of each sale already carries the ITBMS."""
    rows = "".join(
        f"{day:02d}/{month:02d}/2026,F{month}-{day},{day % 3 + 1},5.00,"
        f"{(day % 3 + 1) * 0.35:.2f},{(day % 3 + 1) * 5.35:.2f}\n"
        for day in range(1, 29)
    )
    return f"Fecha,Factura,Cantidad,Precio,ITBMS,Total\n{rows}".encode()


def test_a_total_with_the_tax_inside_is_asked_once_for_every_month(api_url: str) -> None:
    client = ApiClient(api_url)
    for month in (1, 2):
        client.upload("mi-empresa", f"mes_{month}.csv", _with_tax(month))
    # The rest was approved already, as in a company that used an older version.
    client.apply("mi-empresa", client.review("mi-empresa").token, None, accept_safe=True)
    app = _open_page("review")
    texts = [m.value for m in app.markdown]
    title = _t("asks.tax_in_total.question", total="Total", tax="ITBMS")
    assert f"#### {title}" in texts
    assert _t("review.lead_ask", tables=2, rows="56") in texts
    # The row as it came, and what would be left without the tax.
    rows = app.dataframe[0].value
    assert {"Cantidad", "Precio", "ITBMS", "Total"} <= set(rows.columns)
    assert rows[_t("review.without_tax")][0] == f"{float(rows['Total'][0]) / 1.07:.2f}"
    _answer(app, "take_out_tax")

    assert _asked(app) is None
    # One line for both months, and changing it there asks again.
    assert _t("review.every_month") in [c.value for c in app.caption]
    line = _t("groups.take_out_tax")
    assert len([m for m in app.markdown if line in m.value]) == 1
    newest = client.review("mi-empresa").tables[-1]
    (card,) = [c for c in newest.cards if c.finding.code == "tax_in_total"]
    _click(app, f"undo_{newest.table_id}_{card.finding.id}")
    assert _asked(app) is not None


def test_the_detail_screen_does_not_offer_to_remember_the_tax_answer(api_url: str) -> None:
    client = ApiClient(api_url)
    client.upload("mi-empresa", "ventas.csv", _with_tax(1))
    (table,) = client.review("mi-empresa").tables
    (card,) = [c for c in table.cards if c.finding.code == "tax_in_total"]
    app = _open_page("tables")
    # It always holds for every month: a box to choose it would mean nothing.
    boxes = [box.key or "" for box in app.checkbox]
    assert not any(card.finding.id in key for key in boxes)
    assert _t("review.every_month") in [c.value for c in app.caption]
    ignore = [b.key for b in app.button if b.key and b.key.startswith("ignore_")]
    _click(app, next(key for key in ignore if card.finding.id in key))
    assert [rule.code for rule in client.list_rules("mi-empresa")] == ["tax_in_total"]


def test_own_sql_about_the_tax_is_not_shown_as_an_answer_for_every_month(api_url: str) -> None:
    client = ApiClient(api_url)
    client.upload("mi-empresa", "ventas.csv", _with_tax(1))
    (table,) = client.review("mi-empresa").tables
    (card,) = [c for c in table.cards if c.finding.code == "tax_in_total"]
    own = DecisionRequest(action=Action.EDIT, sql="UPDATE target SET total = 10")
    client.decide("mi-empresa", table.table_id, card.finding.id, own)
    app = _open_page("review")
    assert f"undo_{table.table_id}_{card.finding.id}" in [b.key for b in app.button]
    assert _t("review.every_month") not in [c.value for c in app.caption]


def test_a_fix_can_be_left_out_before_approving(api_url: str, fixtures_dir: Path) -> None:
    client = ApiClient(api_url)
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    client.upload("mi-empresa", "ventas.csv", content)
    app = _click(_open_page("review"), "skip")
    fixes = [b.key for b in app.button if b.key and b.key.startswith("leave_out_")]
    _click(app, fixes[0])
    assert fixes[0] not in [b.key for b in app.button]
    left = [c for c in client.review("mi-empresa").tables[0].cards if c.decision]
    assert left
    assert all(c.decision and c.decision.action is Action.IGNORE for c in left)
    _click(app, "approve")
    assert _title(app, "numbers", 3)


def test_approving_stays_with_the_same_client(api_url: str) -> None:
    """Streamlit forgets the sidebar when a button opens another screen."""
    client = ApiClient(api_url)
    client.upload("otra-tienda", "v.csv", b"Fecha,SKU,Total\n15/03/2026,A1,5\n")
    app = _run()
    app.text_input(key="company").input("otra-tienda")
    _open_page("review", app)
    _click(app, "approve")
    assert _title(app, "numbers", 3)
    assert app.session_state["company"] == "otra-tienda"


def test_leaving_a_finding_as_it_is_counts_as_an_answer(api_url: str, fixtures_dir: Path) -> None:
    client = ApiClient(api_url)
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    client.upload("mi-empresa", "ventas.csv", content)
    app = _open_page("review")
    _answer(app, "leave")
    (decided,) = [c for c in client.review("mi-empresa").tables[0].cards if c.decision]
    assert decided.decision is not None
    assert decided.decision.action is Action.IGNORE
    _click(app, "skip")
    assert _t("review.same", count=1) in [e.label for e in app.expander]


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
    sales = [line for line in lines if "Ventas" in line]
    assert len(sales) == 1
    for column in ("Fecha", "Total", "Cant"):
        assert column in sales[0]
    # Once approved, changing a line changes all its cards.
    _click(app, "skip")
    _click(app, "approve")
    _open_page("review", app)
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
    _click(app, "approve")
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


# ---------------------------------------------------------------- the agent


def _write(app: AppTest, label: str, text: str) -> AppTest:
    """Write in a box that is inside a form, and send it."""
    next(box for box in app.text_input if box.label == label).input(text)
    sent = next(b for b in app.button if b.label == _t("review.ask_send"))
    sent.click()
    _choose_language(app, Locale.ES)
    return _run(app)


def _publish(url: str, company: str, content: bytes) -> ApiClient:
    client = ApiClient(url)
    client.upload(company, "ventas.csv", content)
    client.apply(company, client.review(company).token, None, accept_safe=True)
    return client


TWO_MONTHS = b"""Fecha,Factura,SKU,Producto,Total
15/01/2026,F1,A1,Arroz ![x](y),8
16/01/2026,F2,A2,Leche,2
15/02/2026,F3,A1,Arroz ![x](y),5
"""


def test_the_owner_asks_in_their_words_and_the_code_answers(ai_url: str, model: FakeModel) -> None:
    _publish(ai_url, "mi-empresa", TWO_MONTHS)
    app = _open_page("ask")
    model.override = [json.dumps({"topic": "sales", "product": "arroz"})]
    _write(app, _t("chat.lead"), "¿cuánto arroz vendí?")
    texts = [m.value for m in app.markdown]
    assert any("13\\.00" in text for text in texts)
    # A suggestion goes on with the same conversation, without asking the model.
    asked = len(model.asked)
    _click(app, "suggest_top")
    assert len(model.asked) == asked
    assert any(_t("chat.suggest.top") in m.value.replace("\\", "") for m in app.markdown)
    assert not any("![x](" in m.value for m in app.markdown)
    _click(app, "clear_chat")
    assert len(app.chat_message) == 0


def test_without_ai_the_suggestions_still_answer(api_url: str) -> None:
    _publish(api_url, "mi-empresa", TWO_MONTHS)
    app = _open_page("ask")
    assert _t("chat.no_ai") in [c.value for c in app.caption]
    assert _t("chat.lead") not in [box.label for box in app.text_input]
    _click(app, "suggest_change")
    assert any("**50 %**" in m.value for m in app.markdown)


def test_a_question_of_review_can_be_answered_by_writing(
    ai_url: str, fixtures_dir: Path, model: FakeModel
) -> None:
    client = ApiClient(ai_url)
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    client.upload("mi-empresa", "abarroteria.xlsx", content)
    app = _open_page("review")
    asked = _asked(app)
    model.override = [json.dumps({"choice": "ask_user"})]
    # A box that closes when sending would hide what was understood.
    assert not any(box.text_input for box in app.expander)
    _write(app, _t("review.ask"), "no sé")
    assert _t("review.understood_unsure") in [i.value for i in app.info]
    model.override = [json.dumps({"choice": "yes"})]
    _write(app, _t("review.ask"), "sí, es el mismo código")
    # Understanding is not deciding: the owner still has to confirm.
    assert client.review("mi-empresa").relations[0].accepted is None
    _click(app, f"confirm_{asked}")
    assert client.review("mi-empresa").relations[0].accepted is True
    assert _asked(app) != asked


def test_data_about_people_is_pointed_out(api_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    people = b"Fecha,Cliente,Total\n15/03/2026,Ana Ruiz,5\n16/03/2026,Luis Paz,3\n"
    ApiClient(api_url).upload("mi-empresa", "v.csv", people)
    app = _open_page("review")
    assert _t("protection.hint", columns="Cliente") in [m.value for m in app.markdown]
    _choose_language(app, Locale.ES)
    _open_page("protection", app)
    assert any("Cliente" in m.value for m in app.markdown)
    # Nobody answers for the data yet: the operator is told, and then it is shown.
    assert _t("protection.set_contact") in [w.value for w in app.warning]
    monkeypatch.setenv("DATAGUIA_PRIVACY__RESPONSIBLE", "Ana [x](y)")
    monkeypatch.setenv("DATAGUIA_PRIVACY__CONTACT", "6000-0000")
    get_settings.cache_clear()
    _choose_language(app, Locale.ES)
    _run(app)
    assert not app.warning
    shown = [m.value for m in app.markdown]
    assert any("6000" in text for text in shown) and not any("[x](y)" in text for text in shown)


def test_the_clients_view_shows_only_their_business(api_url: str) -> None:
    _publish(api_url, "mi-empresa", TWO_MONTHS)
    _publish(api_url, "otra-tienda", b"Fecha,SKU,Total\n15/03/2026,Z9,5\n")
    app = _open_page("owner")
    assert app.title[0].value == "Mi Empresa"
    assert _t("metrics.net_sales.name") in [m.label for m in app.metric]
    shown = [m.value for m in app.markdown] + [c.value for c in app.caption]
    assert any("50 %" in text for text in shown)  # What to do: sales went down.
    assert not any("otra" in text.lower() for text in shown)
    # Nothing to change there: no company box, no tools, no steps.
    assert not [box for box in app.text_input if box.key == "company"]
    links = [link.label for link in app.get("page_link")]
    assert links == [_t("owner.back")]
    # Back at the tools, the same client is still open.
    _open_page("numbers", app)
    assert app.session_state["company"] == "mi-empresa"


def test_outside_this_computer_personal_data_is_always_hidden(
    api_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    status = AIStatus(
        enabled=True, ready=True, provider="anthropic", model="m", problem=None, local=False
    )
    monkeypatch.setattr(ApiClient, "ai_status", lambda _: status)
    ApiClient(api_url).upload("mi-empresa", "v.csv", b"Fecha,Total\n15/03/2026,5\n")
    app = _open_page("advisor")
    assert _t("ai.mask_forced") in [c.value for c in app.caption]
    assert not app.checkbox
    assert any("Anthropic" in c.value for c in app.caption)


def test_a_link_can_choose_the_language(api_url: str) -> None:
    app = AppTest.from_file(str(APP_PATH))
    app.query_params["lang"] = "en"
    app.run(timeout=TIMEOUT)
    assert not app.exception
    assert app.session_state.locale == "en"
    other = AppTest.from_file(str(APP_PATH))
    other.query_params["lang"] = "xx"
    other.run(timeout=TIMEOUT)
    assert other.session_state.locale == "es"


def test_the_footer_says_where_the_data_goes(api_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    texts = " ".join(c.value for c in _run().sidebar.caption)
    assert _t("footer.private") in texts
    assert "github.com/imanolralvarez/dataguia" in texts
    monkeypatch.setenv("DATAGUIA_LLM__PROVIDER", "anthropic")
    monkeypatch.setenv("DATAGUIA_LLM__ALLOW_REMOTE", "true")
    get_settings.cache_clear()
    texts = " ".join(c.value for c in _run().sidebar.caption)
    assert _t("footer.private") not in texts
    assert _t("footer.remote_ai") in texts


def test_your_data_offers_the_full_backup(api_url: str, fixtures_dir: Path) -> None:
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    ApiClient(api_url).upload("mi-empresa", "ventas.csv", content)
    app = _open_page("data")
    assert app.title[0].value == _t("data_page.title")
    assert any(_t("data_page.download") in str(e.proto) for e in app.get("download_button"))
    # The zip has no password: the screen says how to encrypt it before it leaves.
    assert _t("data_page.backup_lock") in [warning.value for warning in app.warning]
    labels = {m.label for m in app.metric}
    assert {_t("data_page.files"), _t("data_page.tables"), _t("data_page.rows")} <= labels
    # Without a business database, it explains how to connect one.
    assert any(_t("data_page.warehouse_none") in m.value for m in app.markdown)


def test_deleting_a_company_asks_for_its_name(api_url: str, fixtures_dir: Path) -> None:
    client = ApiClient(api_url)
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    client.upload("mi-empresa", "ventas.csv", content)
    app = _open_page("data")
    assert app.button(key="delete_company").disabled
    app.text_input(key="delete_mi-empresa").input("mi-empresa")
    _choose_language(app, Locale.ES)
    _run(app)
    assert not app.button(key="delete_company").disabled
    _click(app, "delete_company")
    assert client.list_tables("mi-empresa") == []


def test_the_public_demo_gives_each_visitor_a_private_company(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATAGUIA_DEMO__ENABLED", "true")
    monkeypatch.setenv("DATAGUIA_LLM__PROVIDER", "none")
    demo = Settings(data_dir=tmp_path, demo=DemoConfig(enabled=True), llm=LLMConfig())
    with _serve(create_app(demo), monkeypatch) as url:
        app = _run()
        # No company box to type someone else's name in, and a clear notice.
        assert not app.text_input
        assert any("demo" in i.value.lower() for i in app.info)
        company = app.session_state["demo_company"]
        assert is_demo(company)
        _click(app, "try_sample")
        assert len(ApiClient(url).list_tables(company)) == 2
        # The private space has a random id, and nobody should read it as a shop's name.
        _click(app, "skip")
        _click(app, "approve")
        _open_page("owner", app)
        assert app.title[0].value == _t("demo.business")
        assert _t("chat.no_ai_demo") in [c.value for c in app.caption]
        # Reloading the page keeps the space; a made-up name doesn't open anything.
        assert app.query_params["demo"] == company
        again = AppTest.from_file(str(APP_PATH))
        again.query_params["demo"] = company
        assert again.run(timeout=TIMEOUT).session_state["demo_company"] == company
        forged = AppTest.from_file(str(APP_PATH))
        forged.query_params["demo"] = "mi-empresa"
        assert forged.run(timeout=TIMEOUT).session_state["demo_company"] != "mi-empresa"
        # Another visitor starts empty.
        assert (
            AppTest.from_file(str(APP_PATH)).run(timeout=TIMEOUT).session_state["demo_company"]
            != company
        )


def test_the_sample_reaches_the_numbers_without_answering(api_url: str) -> None:
    """Who only wants to see the numbers: skip the questions and approve."""
    app = _run()
    _click(app, "try_sample")
    assert _title(app, "review", 2)
    _click(app, "skip")
    _click(app, "approve")
    assert _title(app, "numbers", 3)
    assert _t("metrics.net_sales.name") in {m.label for m in app.metric}
    # Only the safe fixes were taken: every question is still open.
    review = ApiClient(api_url).review("mi-empresa")
    assert review.applied
    asked = [c for table in review.tables for c in table.cards if c.finding.needs_question]
    assert asked
    assert not any(c.decision for c in asked)


def test_whoever_serves_several_clients_starts_at_their_list(api_url: str) -> None:
    client = ApiClient(api_url)
    client.upload("mi-empresa", "v.csv", b"Fecha,Total\n15/03/2026,5\n")
    client.upload("farmacia", "v.csv", b"Fecha,Total\n15/03/2026,7\n")
    app = _run()
    _choose_language(app, Locale.ES)
    _run(app)
    assert _t("clients.title") in [title.value for title in app.title]
    assert any(_t("clients.state.to_review") in m.value for m in app.markdown)
    _click(app, "open_farmacia")
    assert app.session_state["company"] == "farmacia"
    assert _t("clients.title") not in [title.value for title in app.title]
    # A new client is opened by its name; a name that could escape its folder is refused.
    app = _open_page("clients")
    app.text_input(key="_new_client").input("../otra")
    _click(app, "FormSubmitter:new_client-" + _t("clients.create"))
    assert app.session_state["company"] == "mi-empresa"
    assert _t("clients.new_bad") in [error.value for error in app.error]
    # A good name opens it, and it is on the list before it has any file.
    app.text_input(key="_new_client").input("farmacia-central")
    _click(app, "FormSubmitter:new_client-" + _t("clients.create"))
    assert app.session_state["company"] == "farmacia-central"
    listed = {item.company_id: item for item in client.clients() or []}
    assert listed["farmacia-central"].state == "empty"
    assert listed["farmacia-central"].name == "Farmacia Central"


def test_empty_screens_say_what_comes_and_lead_to_the_upload(api_url: str) -> None:
    app = _run()
    _choose_language(app, Locale.ES)
    assert _t("upload.hero") in [s.value for s in _run(app).subheader]
    # Data about people is left out unless someone unticks it.
    assert app.checkbox(key="upload_without_people_mi-empresa").value is True
    for page in ("review", "numbers"):
        app = _open_page(page)
        assert not app.error
        _click(app, f"empty_{page}")
        assert _title(app, "upload", 1)


def test_the_month_of_every_client_and_its_close(api_url: str) -> None:
    client = ApiClient(api_url)
    client.upload("mi-empresa", "v.csv", b"Fecha,Total\n15/03/2026,5\n")
    app = _open_page("clients")
    assert _t("clients.month_title") in "".join(m.value for m in app.markdown)
    piles = {m.label: m.value for m in app.metric}
    assert piles[_t("clients.pile.questions")] == "1"
    assert piles[_t("clients.pile.closed")] == "0"
    # Nothing is closed yet, so there is no report to download.
    assert app.get("download_button")[0].proto.disabled
    # The close applies nothing new: it says what is left to decide.
    app = _click(app, "close_mi-empresa")
    (warning,) = app.warning
    assert _t("clients.close_pending") in warning.value
    assert client.model_status("mi-empresa").current is None
    actions = [entry.action for entry in client.list_audit("mi-empresa")]
    assert "month_close_started" in actions


def test_the_reports_of_every_closed_client_come_in_one_zip(
    api_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    import io
    import sys
    import zipfile

    from dataguia.modeling.decisions import TableDecision, safe_cards

    sys.path.insert(0, str(APP_PATH.parent))
    import clients
    import model

    for module in (clients, model):
        monkeypatch.setattr(module, "t", _t)

    client = ApiClient(api_url)
    ended = local_day().replace(day=1) - dt.timedelta(days=1)
    day = ended.strftime("%d/%m/%Y")
    client.upload("bodega", "v.csv", f"Fecha,Total\n{day},5\n{day},7\n".encode())
    assert not client.close_month("bodega").closed
    accept = DecisionRequest(action=Action.ACCEPT)
    client.decide_many(
        "bodega",
        [
            TableDecision(table_id=table.table_id, finding_id=card.finding.id, request=accept)
            for table in client.review("bodega").tables
            for card in safe_cards(table)
        ],
    )
    assert client.close_month("bodega").closed
    client.note_control("bodega", f"{ended:%Y-%m}", 12)
    (item,) = client.clients() or []
    assert item.state == "ready"
    assert item.last_close_minutes is not None

    with zipfile.ZipFile(io.BytesIO(clients._reports(client, [item]))) as archive:
        names = archive.namelist()
        page = archive.read(next(name for name in names if name.endswith(".html"))).decode()
    assert len(names) == 2
    assert all(name.startswith("bodega/") for name in names)
    # The register said 12: the report says it matches.
    assert 'class="match"' in page
    assert {name.rsplit(".", 1)[1] for name in names} == {"html", "xlsx"}


def test_a_month_cut_short_says_so_instead_of_closed(api_url: str) -> None:
    from dataguia.modeling.decisions import TableDecision, safe_cards

    client = ApiClient(api_url)
    ended = local_day().replace(day=1) - dt.timedelta(days=1)
    day = ended.replace(day=15).strftime("%d/%m/%Y")
    client.upload("mi-empresa", "v.csv", f"Fecha,Total\n{day},5\n{day},7\n".encode())
    accept = DecisionRequest(action=Action.ACCEPT)
    client.decide_many(
        "mi-empresa",
        [
            TableDecision(table_id=table.table_id, finding_id=card.finding.id, request=accept)
            for table in client.review("mi-empresa").tables
            for card in safe_cards(table)
        ],
    )
    app = _click(_open_page("clients"), "close_mi-empresa")
    assert client.model_status("mi-empresa").current is not None
    assert not app.success
    (warning,) = app.warning
    assert warning.value == _t("clients.cut", date=day)
    piles = {m.label: m.value for m in app.metric}
    assert piles[_t("clients.pile.closed")] == "0"
    assert piles[_t("clients.pile.waiting")] == "1"


def _last_day_of_last_month() -> dt.date:
    return local_day().replace(day=1) - dt.timedelta(days=1)


def _said(elements: Any) -> str:
    """Every text of a kind, without the marks that keep it from being markdown."""
    return " ".join(element.value for element in elements).replace("\\", "")


def _month(day: dt.date) -> str:
    return f"{_t(f'months.{day:%m}')} {day.year}"


def test_the_numbers_are_compared_with_the_register(api_url: str) -> None:
    day = _last_day_of_last_month()
    client = _publish(api_url, "mi-empresa", f"Fecha,Total\n{day:%d/%m/%Y},100\n".encode())
    app = _open_page("numbers")
    # Nobody typed it yet: no judgment, only the question.
    assert not app.success
    amounts = {"month": _month(day), "report": "B/. 100.00"}
    app.number_input(key="control_mi-empresa").set_value(107.0)
    _click(app, "control_save_mi-empresa")
    said = _said(app.warning)
    assert _t("control.differs", control="B/. 107.00", difference="B/. 7.00", **amounts) in said
    assert _t("control.reason.tax") in said
    app.number_input(key="control_mi-empresa").set_value(100.0)
    _click(app, "control_save_mi-empresa")
    assert _said(app.success) == _t("control.ok", control="B/. 100.00", **amounts)
    # The owner sees it too, in their own words.
    owner = _open_page("owner", app)
    ok = _t("brief.control_ok", control="B/. 100.00", **amounts)
    assert ok in _said(owner.caption)
    # Emptying the field takes the number back.
    app = _open_page("numbers", app)
    app.number_input(key="control_mi-empresa").set_value(None)
    _click(app, "control_save_mi-empresa")
    control = client.model_status("mi-empresa").control
    assert control is not None and control.control is None


def test_a_close_that_does_not_match_waits_and_its_report_too(api_url: str) -> None:
    day = _last_day_of_last_month()
    client = _publish(api_url, "bodega", f"Fecha,Total\n{day:%d/%m/%Y},100\n".encode())
    app = _open_page("clients")
    assert _t("control.pending", month=_month(day)) in _said(app.caption)
    app.number_input(key="close_total_bodega_0").set_value(150.0)
    _click(app, "close_bodega")
    assert any(_t("clients.state.mismatch") in m.value for m in app.markdown)
    # The window starts over, so on a phone it doesn't cover the answer.
    assert app.number_input(key="close_total_bodega_1").value is None
    (warning,) = app.warning
    assert _t("control.reason.missing") in warning.value
    # What to do if the difference is already explained.
    assert _t("clients.mismatch") in warning.value
    # It doesn't say "closed", and its report is not in the zip of the ones that are ready.
    assert not app.success
    piles = {m.label: m.value for m in app.metric}
    assert piles[_t("clients.pile.closed")] == "0"
    assert piles[_t("clients.pile.questions")] == "1"
    # The client brings the right number: the month is closed.
    client.note_control("bodega", f"{day:%Y-%m}", 100)
    app = _open_page("clients", app)
    assert _t("control.matched", month=_month(day)) in _said(app.caption)
    assert not app.warning


def test_a_client_without_new_files_is_flagged_to_delete(
    api_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sys

    sys.path.insert(0, str(APP_PATH.parent))
    import clients

    ApiClient(api_url).upload("bodega", "v.csv", b"Fecha,Total\n15/03/2026,5\n")
    app = _open_page("clients")
    assert not app.warning
    uploaded = local_day()
    for days, notice in ((40, "stale"), (50, "overdue")):
        later = uploaded + dt.timedelta(days=days)
        monkeypatch.setattr(clients, "local_day", lambda later=later, **_: later)
        app = _open_page("clients")
        deadline = (uploaded + dt.timedelta(days=46)).strftime("%d/%m/%Y")
        expected = _t(f"clients.retention.{notice}", days=days, date=deadline)
        assert expected in [warning.value for warning in app.warning]


def test_each_client_starts_without_people_and_the_next_screen_says_so(api_url: str) -> None:
    app = _run()
    app.checkbox(key="upload_without_people_mi-empresa").uncheck()
    app.sidebar.text_input(key="company").input("farmacia")
    _choose_language(app, Locale.ES)
    _run(app)
    # Unticked for one client is not unticked for the next one.
    assert app.checkbox(key="upload_without_people_farmacia").value is True
    _drop_files(app, ("v.csv", b"Fecha,Cliente,Total\n15/03/2026,Ana Ruiz,5\n"))
    assert _title(app, "review", 2)
    said = _t("upload.people_left_out", columns="Cliente")
    assert any(said in caption.value for caption in app.caption)


def _place(app: AppTest, key: str) -> int:
    """Which child of the screen holds a button."""
    return next(
        place
        for place, child in app.main.children.items()
        if any(getattr(node, "key", None) == key for node in child)
    )


def test_an_open_window_stays_on_its_client(api_url: str) -> None:
    """Streamlit remembers an open window by its place on the screen.

    If the cards moved one place, the open "Close month" of a client would turn into the one
    of the next client, and the file could be uploaded there.
    """
    for company in ("bodega", "farmacia"):
        ApiClient(api_url).upload(company, "v.csv", b"Fecha,Total\n15/03/2026,5\n")
    app = _open_page("clients")
    place = _place(app, "close_farmacia")
    assert _place(_open_page("clients", app), "close_farmacia") == place
    app.text_input(key="_new_client").input("../otra")
    _click(app, "FormSubmitter:new_client-" + _t("clients.create"))
    assert _t("clients.new_bad") in [error.value for error in app.error]
    assert _place(app, "close_farmacia") == place
    # Each name is on its card and again in its window, which says whose month it closes.
    names = [text.value for text in app.markdown]
    assert (names.count("**bodega**"), names.count("**farmacia**")) == (2, 2)


def test_the_file_of_a_close_is_read_once(api_url: str) -> None:
    client = ApiClient(api_url)
    client.upload("bodega", "v.csv", b"Fecha,Total\n15/03/2026,5\n")
    app = _open_page("clients")
    april = b"Fecha,Cliente,Total\n15/04/2026,Ana Ruiz,7\n"
    app.file_uploader[0].set_value(("abril.csv", april, ""))
    _click(app, "close_bodega")
    said = _t("upload.people_left_out", columns="Cliente")
    assert any(said in caption.value for caption in app.caption)
    # The field is empty again: a second click closes the month without another copy.
    _click(app, "close_bodega")
    assert len(client.list_tables("bodega")) == 2
    # Whoever opened the client to answer doesn't find the old notice on the way back.
    assert app.warning
    _click(app, "open_bodega")
    assert not _open_page("clients", app).warning


def test_a_chart_never_meets_pandas_half_loaded() -> None:
    """Plotly looks at pandas without waiting for it. On a server that just started, a chart
    drawn while another visit was loading it failed."""
    code = "import sys, charts; sys.exit('pandas' not in sys.modules)"
    run = subprocess.run([sys.executable, "-c", code], cwd=APP_PATH.parent, timeout=60)
    assert run.returncode == 0


def test_the_first_visit_sees_that_it_is_loading() -> None:
    """A server that just started still has every module to load: not on a blank page."""
    code = """
import contextlib, os, runpy, sys
import streamlit as st

@contextlib.contextmanager
def spinner(text):
    first = "dataguia.settings" not in sys.modules
    yield
    os._exit(0 if first and "upload" in sys.modules else 1)

st.spinner = spinner
runpy.run_path("app.py", run_name="__main__")
sys.exit("nothing said that it was loading")
"""
    env = os.environ | {"DATAGUIA_API_BASE_URL": "http://127.0.0.1:9"}
    run = subprocess.run([sys.executable, "-c", code], cwd=APP_PATH.parent, env=env, timeout=60)
    assert run.returncode == 0
