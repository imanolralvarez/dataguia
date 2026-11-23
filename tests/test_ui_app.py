"""Smoke tests for the Streamlit page, run headless with Streamlit's AppTest."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from dataguia.i18n import get_translator
from dataguia.settings import Locale, get_settings

APP_PATH = Path(__file__).resolve().parents[1] / "ui" / "app.py"
UNREACHABLE_URL = "http://127.0.0.1:9"


@pytest.fixture(autouse=True)
def api_unreachable(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Point the UI to a closed local port so the health check fails fast."""
    monkeypatch.setenv("DATAGUIA_API_BASE_URL", UNREACHABLE_URL)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_page_renders_in_spanish_by_default() -> None:
    app = AppTest.from_file(str(APP_PATH)).run(timeout=30)
    assert not app.exception
    assert app.title[0].value == get_translator().t("app.title", Locale.ES)
    expected_error = get_translator().t("health.api_down", Locale.ES, url=UNREACHABLE_URL)
    assert app.error[0].value == expected_error


def test_switching_language_changes_texts() -> None:
    app = AppTest.from_file(str(APP_PATH)).run(timeout=30)
    # AppTest can't reuse our format_func, so pick the option by its position.
    app.sidebar.selectbox[0].select_index(list(Locale).index(Locale.EN)).run(timeout=30)
    assert not app.exception
    translator = get_translator()
    assert app.subheader[0].value == translator.t("health.title", Locale.EN)
    # The connection status must stay visible, now in English.
    assert app.error[0].value == translator.t("health.api_down", Locale.EN, url=UNREACHABLE_URL)
