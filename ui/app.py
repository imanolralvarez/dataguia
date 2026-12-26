"""Streamlit UI. Run with ``uv run streamlit run ui/app.py``.

Three steps (upload, review, numbers) and a menu with everything else. Each screen is a
page with its own address, so only the open one asks the API for data.
Every visible text comes from ``locales/``; data always comes from the API.
"""

import logging
from collections.abc import Callable
from pathlib import Path

import streamlit as st
from streamlit.runtime.scriptrunner_utils.exceptions import ScriptControlException

ASSETS = Path(__file__).resolve().parent / "assets"
# Before our own modules: with the first element, Streamlit walks through every module loaded
# so far, and with ours in it takes 2 seconds more.
st.html(f"<style>{(ASSETS / 'style.css').read_text(encoding='utf-8')}</style>")
# A server that just started loads them all here, while the first visit waits.
with st.spinner("DataGuía"):
    import steps
    from advisor import draw_advisor
    from assistant import draw_ask
    from clients import COMPANY, draw_clients
    from data import draw_data
    from dataguia import __version__
    from dataguia.api.client import ApiClient, ApiError
    from dataguia.regional import local_time
    from dataguia.settings import Locale, get_settings
    from dataguia.storage.demo import is_demo, new_company
    from model import draw_numbers
    from owner import PAGE as OWNER
    from owner import draw_owner
    from protection import draw_notice, draw_protection
    from review import draw_review
    from tables import draw_tables
    from texts import (
        SESSION_KEY,
        audit_detail,
        error_text,
        plain,
        private_text,
        remember_tables,
        t,
        translate_uploader,
    )
    from upload import draw_upload

logger = logging.getLogger("dataguia.ui")
DEFAULT_COMPANY = "mi-empresa"
DEMO_PARAM = "demo"
REPOSITORY = "https://github.com/imanolralvarez/dataguia"
LOGO = ASSETS / "logo.svg"
ICON = ASSETS / "icon.svg"

settings = get_settings()
steps.keep_fields("locale", COMPANY)
if "locale" not in st.session_state:
    # A shared link can choose the language: ...?lang=en
    asked = st.query_params.get("lang")
    known = {locale.value for locale in Locale}
    st.session_state.locale = asked if asked in known else settings.default_locale.value


def draw_rules(client: ApiClient, company: str) -> None:
    """Remembered decisions."""
    st.title(t("rules.title"))
    rules = client.list_rules(company)
    if not rules:
        st.info(t("rules.none"))
    for rule in rules:
        text, button = st.columns([4, 1])
        decision = t(f"cards.decided_{rule.action}")
        text.write(
            f"{decision}: {t(f'rule_names.{rule.code}')} ({plain(', '.join(rule.finding_columns))})"
        )
        if button.button(t("rules.delete"), key=f"rule_{rule.id}"):
            client.delete_rule(company, rule.id)
            st.rerun()


def draw_audit(client: ApiClient, company: str) -> None:
    """Audit log and its export."""
    st.title(t("audit_view.title"))
    st.write(t("audit_view.explanation"))
    entries = client.list_audit(company)
    zone = settings.validation.timezone
    st.dataframe(
        {
            t("audit_view.when"): [
                local_time(e.created_at, zone).strftime("%d/%m/%Y %H:%M") for e in entries
            ],
            t("audit_view.who"): [e.user for e in entries],
            t("audit_view.what"): [t(f"audit.{e.action}") for e in entries],
            t("audit_view.detail"): [audit_detail(e.detail) for e in entries],
            "SQL": [e.sql or "" for e in entries],
        },
        hide_index=True,
    )
    # The script is only made when the user asks for it.
    st.download_button(
        t("audit_view.download"),
        lambda: client.audit_sql(company),
        file_name=f"{company}.sql",
        mime="application/sql",
        on_click="ignore",
    )


def draw_login(client: ApiClient) -> None:
    """The operator's login, before anything else is shown."""
    st.title(t("login.title"))
    with st.form("login"):
        username = st.text_input(t("login.username"), autocomplete="username")
        password = st.text_input(
            t("login.password"), type="password", autocomplete="current-password"
        )
        if st.form_submit_button(t("login.submit"), type="primary"):
            try:
                st.session_state[SESSION_KEY] = client.login(username, password)
            except ApiError as error:
                st.error(error_text(error))
            else:
                st.rerun()
    with st.expander(t("protection.notice_title"), icon=":material/shield_person:"):
        draw_notice(signing_in=True)


def signed_out(error: ApiError) -> None:
    """A session that ended (it expired, or the server restarted) shows the login again."""
    if error.code == "unauthorized" and st.session_state.pop(SESSION_KEY, None) is not None:
        st.rerun()


def draw_logout(client: ApiClient) -> None:
    """Close the session: the token stops working on the server, not only here."""
    if SESSION_KEY in st.session_state and st.button(t("login.logout"), icon=":material/logout:"):
        client.logout()
        del st.session_state[SESSION_KEY]
        st.rerun()


def draw_footer() -> None:
    """Version, license and where the code is: who made the app and how to check it."""
    st.divider()
    if settings.demo.enabled:
        st.caption(f":material/timer: {t('footer.demo', hours=_hours())}")
    # Only true while no AI outside this computer is turned on.
    elif settings.llm.is_local:
        st.caption(f":material/lock: {private_text('footer.private')}")
    else:
        st.caption(f":material/cloud: {t('footer.remote_ai')}")
    st.caption(t("footer.version", version=__version__, url=REPOSITORY))


def _hours() -> str:
    return f"{settings.demo.keep_hours:g}"


def choose_company() -> str:
    """The company to work on. In the public demo, a private one per visitor."""
    if settings.demo.enabled:
        # Kept in the address too, so reloading the page doesn't lose the visitor's work.
        asked = st.query_params.get(DEMO_PARAM, "")
        fallback = asked if is_demo(asked) else new_company()
        company: str = st.session_state.setdefault("demo_company", fallback)
        if st.query_params.get(DEMO_PARAM) != company:
            st.query_params[DEMO_PARAM] = company
        return company
    # A key, so the clients screen can open another company.
    return str(st.session_state.setdefault(COMPANY, DEFAULT_COMPANY)).strip()


def draw_sidebar(client: ApiClient, page: str) -> None:
    """The operator's menu. In the client's view there is only the way back."""
    if page == OWNER:
        st.caption(t("owner.preview"))
        steps.link_to("numbers", t("owner.back"))
    else:
        if not settings.demo.enabled:
            st.text_input(t("company.label"), key=COMPANY, help=t("company.help"))
        steps.draw_menu()
        draw_logout(client)
    draw_footer()


def _page(path: str, title: str, draw: Callable[[], None], default: bool = False) -> st.Page:
    def safe_draw() -> None:
        try:
            draw()
        except ApiError as error:
            signed_out(error)
            st.error(error_text(error))
        except ScriptControlException:
            # st.rerun, st.stop and st.switch_page work by raising these.
            raise
        except Exception as error:  # noqa: BLE001 - nobody should see a traceback
            # The detail goes to the log; the person gets a clear message in their language.
            logger.exception("Unexpected error on the %s screen", path)
            st.error(t("errors.unexpected"), icon=":material/error:")
            with st.expander(t("errors.unexpected_detail")):
                st.code(f"{type(error).__name__}: {error}", language=None)

    return st.Page(safe_draw, title=title, url_path=path, default=default)


def build_pages(client: ApiClient, company: str, *, first_visit: bool) -> dict[str, st.Page]:
    """Every screen. The addresses are the same in every language."""

    def step(name: str) -> str:
        return f"{steps.STEPS.index(name) + 1}. {t(f'steps.{name}')}"

    pages = {
        "upload": _page(
            "upload",
            step("upload"),
            lambda: draw_upload(client, company, first_visit=first_visit),
            default=True,
        ),
        "review": _page("review", step("review"), lambda: draw_review(client, company)),
        "numbers": _page("numbers", step("numbers"), lambda: draw_numbers(client, company)),
        "ask": _page("ask", t("chat.title"), lambda: draw_ask(client, company)),
        OWNER: _page(OWNER, t("owner.title"), lambda: draw_owner(client, company)),
        "advisor": _page("advisor", t("advisor.title"), lambda: draw_advisor(client, company)),
        "tables": _page("tables", t("tables.title"), lambda: draw_tables(client, company)),
        "data": _page("data", t("data_page.title"), lambda: draw_data(client, company)),
        "protection": _page(
            "protection", t("protection.title"), lambda: draw_protection(client, company)
        ),
        "rules": _page("rules", t("rules.title"), lambda: draw_rules(client, company)),
        "audit": _page("audit", t("audit_view.title"), lambda: draw_audit(client, company)),
    }
    # The list of every client is for the operator, never for demo visitors.
    if not settings.demo.enabled:
        clients = _page("clients", t("clients.title"), lambda: draw_clients(client, company))
        pages = {"clients": clients, **pages}
    return pages


def main() -> None:
    """Draw the page."""
    st.set_page_config(page_title=t("app.title"), page_icon=str(ICON), layout="wide")
    st.logo(str(LOGO), icon_image=str(ICON), size="large")
    with st.sidebar:
        st.caption(t("app.tagline"))
        st.selectbox(
            t("language.label"),
            options=[locale.value for locale in Locale],
            format_func=lambda code: t(f"language.{code}"),
            key="locale",
        )
        translate_uploader(st.get_option("server.maxUploadSize"))
    client = ApiClient(settings.api_base_url, token=st.session_state.get(SESSION_KEY))
    if SESSION_KEY not in st.session_state and client.login_required():
        draw_login(client)
        return
    company = choose_company()
    visited: set[str] = st.session_state.setdefault("visited", set())
    pages = build_pages(client, company, first_visit=company not in visited)
    steps.register(pages)
    current = st.navigation(list(pages.values()), position="hidden")
    with st.sidebar:
        draw_sidebar(client, current.url_path)
    if current.url_path != OWNER:
        steps.draw_steps()
    steps.start_at_top(current.url_path)
    if client.health() is None:
        st.error(t("health.api_down", url=settings.api_base_url))
        return
    if settings.demo.enabled:
        if current.url_path in ("", "upload"):
            st.info(t("demo.banner", hours=_hours(), url=REPOSITORY), icon=":material/science:")
        else:
            st.caption(f":material/science: {t('demo.short', hours=_hours())}")
    # Whoever serves several clients starts at their list, once per visit.
    if not settings.demo.enabled and not st.session_state.get("_started"):
        st.session_state["_started"] = True
        if current.url_path in ("", "upload"):
            try:
                several = len(client.clients() or []) > 1
            except ApiError as error:
                signed_out(error)
                raise
            if several:
                steps.go_to("clients")
    visited.add(company)
    if company:
        try:
            remember_tables(client.list_tables(company))
        except ApiError as error:
            signed_out(error)
            remember_tables([])
    current.run()


main()
