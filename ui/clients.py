"""The operator's screen: every client at a glance, to open one or take its backup."""

import datetime as dt
import re
from typing import Literal

import streamlit as st

from charts import money
from data import default_name
from dataguia.api.client import ApiClient
from dataguia.bi.clients import ClientState, ClientSummary
from dataguia.regional import local_time
from dataguia.settings import get_settings
from dataguia.storage.profile import BRAND_COLORS, Profile
from texts import month_name, plain, t

COMPANY = "company"
"""Key of the company field in the sidebar."""
_PENDING = "_open_client"
_NEW = "_new_client"
_BAD = "_new_client_bad"
# Same rule as the workspace folder; the API checks it again.
_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,62}")
# Not only a color: each state also has its own icon and words.
type _Color = Literal["gray", "orange", "blue", "green"]
_LOOK: dict[ClientState, tuple[_Color, str]] = {
    ClientState.EMPTY: ("gray", ":material/inbox:"),
    ClientState.TO_REVIEW: ("orange", ":material/rule:"),
    ClientState.QUESTIONS: ("orange", ":material/help:"),
    ClientState.OUTDATED: ("blue", ":material/sync:"),
    ClientState.READY: ("green", ":material/check_circle:"),
}
# Where each state is worked on.
_PAGE = {
    ClientState.EMPTY: "upload",
    ClientState.TO_REVIEW: "review",
    ClientState.QUESTIONS: "numbers",
    ClientState.OUTDATED: "review",
    ClientState.READY: "numbers",
}


def _open(company: str, page: str) -> None:
    # A callback runs before the sidebar field is drawn again, so it may change it.
    st.session_state[COMPANY] = company
    st.session_state[_PENDING] = page


def _create(client: ApiClient) -> None:
    name = st.session_state.get(_NEW, "").strip()
    if _NAME.fullmatch(name):
        # A saved name is what puts a client without files on the list.
        if client.profile(name) is None:
            client.save_profile(name, Profile(name=default_name(name), color=BRAND_COLORS[0]))
        _open(name, "upload")
    else:
        st.session_state[_BAD] = True


def _date(value: dt.datetime) -> str:
    return local_time(value, get_settings().validation.timezone).strftime("%d/%m/%Y")


def _draw_client(client: ApiClient, item: ClientSummary, current: str) -> None:
    color, icon = _LOOK[item.state]
    with st.container(border=True):
        name, actions = st.columns([3, 2], vertical_alignment="center")
        title = (
            f"**{plain(item.name)}** · `{item.company_id}`"
            if item.name
            else f"**{item.company_id}**"
        )
        name.markdown(title)
        name.badge(t(f"clients.state.{item.state.value}"), icon=icon, color=color)
        lines = [
            t("clients.files", count=item.files, date=_date(item.last_upload))
            if item.last_upload
            else t("clients.no_files"),
            t("clients.last_backup", date=_date(item.last_backup))
            if item.last_backup
            else t("clients.never_backed_up"),
        ]
        if item.last_month and item.net_sales is not None:
            lines.insert(
                1,
                t("clients.sales", month=month_name(item.last_month), amount=money(item.net_sales)),
            )
        name.caption("  \n".join(lines))
        buttons = actions.container(horizontal=True, horizontal_alignment="right")
        if item.company_id == current:
            buttons.caption(t("clients.current"))
        buttons.button(
            t("clients.open"),
            key=f"open_{item.company_id}",
            on_click=_open,
            args=(item.company_id, _PAGE[item.state]),
            type="primary" if item.state != ClientState.READY else "secondary",
        )
        if item.files:
            buttons.download_button(
                t("clients.backup"),
                lambda: client.backup(item.company_id),
                file_name=f"{item.company_id}.zip",
                mime="application/zip",
                on_click="ignore",
                key=f"backup_{item.company_id}",
                icon=":material/download:",
            )


def draw_clients(client: ApiClient, current: str) -> None:
    """Every client and a field to start a new one."""
    import steps

    page = st.session_state.pop(_PENDING, None)
    if page:
        steps.go_to(page)
    st.title(t("clients.title"))
    st.write(t("clients.help"))
    clients = client.clients() or []
    if not clients:
        st.info(t("clients.none"), icon=":material/group_add:")
    with st.form("new_client", border=False):
        field, button = st.columns([3, 2], vertical_alignment="bottom")
        field.text_input(t("clients.new"), help=t("clients.new_help"), key=_NEW)
        button.form_submit_button(
            t("clients.create"), icon=":material/add:", on_click=_create, args=(client,)
        )
    if st.session_state.pop(_BAD, False):
        st.error(t("clients.new_bad"))
    for item in clients:
        _draw_client(client, item, current)
