"""With a login, the page shows nothing but the form until the operator signs in."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from pydantic import SecretStr
from streamlit.testing.v1 import AppTest

from dataguia.api.main import create_app
from dataguia.auth import hash_password
from dataguia.settings import AuthConfig, Locale, Settings
from tests.test_ui_app import APP_PATH, TIMEOUT, _choose_language, _serve, _t

PASSWORD = "una-clave-larga-de-prueba"


@pytest.fixture
def api_url(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    stored = SecretStr(hash_password(PASSWORD, n=2**10, p=1))
    settings = Settings(data_dir=tmp_path, auth=AuthConfig(password_hash=stored))
    with _serve(create_app(settings), monkeypatch) as url:
        yield url


def _sign_in(app: AppTest, password: str) -> AppTest:
    app.text_input[0].input("operador")
    app.text_input[1].input(password)
    app.button[0].click()
    return _rerun(app)


def _rerun(app: AppTest) -> AppTest:
    # AppTest can't map the language box back through its format_func: pick it again.
    _choose_language(app, Locale.ES)
    return app.run(timeout=TIMEOUT)


def test_login_comes_first_and_then_the_app(api_url: str) -> None:
    app = AppTest.from_file(str(APP_PATH)).run(timeout=TIMEOUT)
    assert not app.exception
    assert [title.value for title in app.title] == [_t("login.title", Locale.ES)]
    # Anyone can read the notice before signing in, and it talks about the server.
    assert _t("protection.where_server", Locale.ES) in [m.value for m in app.markdown]
    # Nothing of the app is drawn yet: not even the company box.
    assert len(app.text_input) == 2

    _sign_in(app, "no-es-la-clave")
    assert _t("errors.login_failed", Locale.ES) in [error.value for error in app.error]

    _sign_in(app, PASSWORD)
    assert not app.exception
    assert _t("login.title", Locale.ES) not in [title.value for title in app.title]
    # On a server the data isn't on "this computer", and the page must not say so.
    footer = " ".join(caption.value for caption in app.sidebar.caption)
    assert _t("footer.private_server", Locale.ES) in footer
    assert _t("footer.private", Locale.ES) not in footer
    logout = [b for b in app.sidebar.button if b.label == _t("login.logout", Locale.ES)]
    logout[0].click()
    _rerun(app)
    assert [title.value for title in app.title] == [_t("login.title", Locale.ES)]
