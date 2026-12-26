"""The operator's screen: every client at a glance, to open one or take its backup."""

import datetime as dt
import io
import re
import zipfile
from typing import Literal

import streamlit as st
from streamlit.delta_generator import DeltaGenerator
from streamlit.runtime.uploaded_file_manager import UploadedFile

from charts import money
from control import difference_text, quiet_text
from data import default_name, report_profile
from dataguia.api.client import ApiClient, ApiError
from dataguia.bi.brief import brief_file_day, build_brief
from dataguia.bi.clients import ClientState, ClientSummary, retention
from dataguia.modeling.closing import MonthClose
from dataguia.modeling.control import last_month
from dataguia.regional import local_day, local_time
from dataguia.settings import get_settings
from dataguia.storage.profile import BRAND_COLORS, Profile
from model import excel_report
from protection import draw_left_out, people_checkbox, remember_left_out
from texts import error_text, month_name, plain, t

COMPANY = "company"
"""Key of the company field in the sidebar."""
_PENDING = "_open_client"
_NEW = "_new_client"
_BAD = "_new_client_bad"
_CLOSED = "_month_close"
"""Company -> what its last close said, to show it on its card."""
_READ = "_month_files_read"
"""Company -> how many files were read from its card."""
# Same rule as the workspace folder; the API checks it again.
_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,62}")
# Not only a color: each state also has its own icon and words.
type _Color = Literal["gray", "orange", "blue", "green"]
_LOOK: dict[ClientState, tuple[_Color, str]] = {
    ClientState.EMPTY: ("gray", ":material/inbox:"),
    ClientState.TO_REVIEW: ("orange", ":material/rule:"),
    ClientState.QUESTIONS: ("orange", ":material/help:"),
    ClientState.OUTDATED: ("blue", ":material/sync:"),
    ClientState.WAITING: ("gray", ":material/schedule:"),
    ClientState.CUT: ("orange", ":material/event_busy:"),
    ClientState.MISMATCH: ("orange", ":material/balance:"),
    ClientState.READY: ("green", ":material/check_circle:"),
}
# The three piles of the month: closed, waiting for a file, or with questions.
_PILE = {
    ClientState.READY: "closed",
    ClientState.EMPTY: "waiting",
    ClientState.WAITING: "waiting",
    ClientState.CUT: "waiting",
    ClientState.TO_REVIEW: "questions",
    ClientState.QUESTIONS: "questions",
    ClientState.OUTDATED: "questions",
    ClientState.MISMATCH: "questions",
}
# Where each state is worked on.
_PAGE = {
    ClientState.EMPTY: "upload",
    ClientState.TO_REVIEW: "review",
    ClientState.QUESTIONS: "numbers",
    ClientState.OUTDATED: "review",
    ClientState.WAITING: "upload",
    # Its numbers are there: its own report can still be sent if the shop was closed.
    ClientState.CUT: "numbers",
    ClientState.MISMATCH: "numbers",
    ClientState.READY: "numbers",
}


def _open(company: str, page: str) -> None:
    # A callback runs before the sidebar field is drawn again, so it may change it.
    st.session_state[COMPANY] = company
    st.session_state[_PENDING] = page
    # Its notice asked to open it. Left on the card, it would list questions already answered.
    st.session_state.get(_CLOSED, {}).pop(company, None)


def _create(client: ApiClient) -> None:
    name = st.session_state.get(_NEW, "").strip()
    if _NAME.fullmatch(name):
        # A saved name is what puts a client without files on the list.
        if client.profile(name) is None:
            client.save_profile(name, Profile(name=default_name(name), color=BRAND_COLORS[0]))
        _open(name, "upload")
    else:
        st.session_state[_BAD] = True


def _title(item: ClientSummary) -> str:
    company = item.company_id
    return f"**{plain(item.name)}** · `{company}`" if item.name else f"**{company}**"


def _date(value: dt.datetime) -> str:
    return local_time(value, get_settings().validation.timezone).strftime("%d/%m/%Y")


def _time(minutes: float) -> str:
    """An automatic close takes seconds: say so instead of "0.0 min"."""
    return t("clients.minutes", minutes=minutes) if minutes >= 1 else t("clients.under_minute")


def _draw_retention(last_upload: dt.datetime) -> None:
    """A client that stopped sending files: its data must be returned and deleted in time."""
    settings = get_settings()
    zone, privacy = settings.validation.timezone, settings.privacy
    uploaded = local_time(last_upload, zone).date()
    idle = (local_day(timezone=zone) - uploaded).days
    notice = retention(idle, privacy.stale_days, privacy.delete_days)
    if notice:
        deadline = uploaded + dt.timedelta(days=privacy.stale_days + privacy.delete_days)
        text = t(f"clients.retention.{notice.value}", days=idle, date=deadline.strftime("%d/%m/%Y"))
        st.warning(text, icon=":material/auto_delete:")


def _close(
    client: ApiClient,
    company: str,
    file: UploadedFile | None,
    month: str,
    total: float | None,
    *,
    without_people: bool,
) -> None:
    """Upload the new month, if there is one, and close it. The result shows on the card.

    ``total`` is what the client's register says it sold in ``month``.
    """
    try:
        with st.spinner(t("clients.closing")):
            if file is not None:
                content = file.getvalue()
                read = client.upload(company, file.name, content, without_people=without_people)
                remember_left_out(company, read.dropped)
            # A new key closes the window, which covers the answer on a phone, and empties
            # its fields, so a second click doesn't read the file again.
            count = st.session_state.setdefault(_READ, {})
            count[company] = count.get(company, 0) + 1
            if total is not None:
                client.note_control(company, month, total)
            st.session_state.setdefault(_CLOSED, {})[company] = client.close_month(company)
    except ApiError as error:
        st.error(error_text(error))
    else:
        st.rerun()


def _draw_close(client: ApiClient, item: ClientSummary, where: DeltaGenerator) -> None:
    count = st.session_state.get(_READ, {}).get(item.company_id, 0)
    key = f"close_window_{item.company_id}_{count}"
    with where.popover(t("clients.close"), icon=":material/event_available:", key=key):
        st.markdown(_title(item))
        st.caption(t("clients.close_help"))
        file = st.file_uploader(
            t("clients.close_file"),
            type=["csv", "xlsx", "xls", "json"],
            key=f"close_file_{item.company_id}_{count}",
        )
        without_people = people_checkbox(f"close_without_people_{item.company_id}_{count}")
        month = last_month(local_day(timezone=get_settings().validation.timezone))
        # Side by side, so the button is in sight on a small laptop.
        register, go = st.columns([3, 1], vertical_alignment="bottom")
        total = register.number_input(
            t("clients.close_total", month=month_name(month)),
            value=None,
            step=0.01,
            format="%.2f",
            help=t("clients.close_total_help"),
            key=f"close_total_{item.company_id}_{count}",
        )
        if go.button(t("clients.close_go"), key=f"close_{item.company_id}", type="primary"):
            _close(client, item.company_id, file, month, total, without_people=without_people)


def _draw_result(result: MonthClose) -> None:
    """Closed in so many minutes, or exactly what a person still has to answer."""
    if result.closed:
        st.success(t("clients.closed", time=_time(result.minutes or 0)), icon=":material/task_alt:")
    else:
        lines = [t(f"closing.pending.{p.kind.value}", count=p.count) for p in result.pending]
        st.warning("  \n".join([t("clients.close_pending"), *(f"- {line}" for line in lines)]))
    if result.from_rules:
        st.caption(t("clients.from_rules", count=result.from_rules))


def _draw_client(client: ApiClient, item: ClientSummary, current: str) -> None:
    color, icon = _LOOK[item.state]
    with st.container(border=True):
        name, actions = st.columns([3, 2], vertical_alignment="center")
        name.markdown(_title(item))
        name.badge(t(f"clients.state.{item.state.value}"), icon=icon, color=color)
        lines = [
            t("clients.files", count=item.files, date=_date(item.last_upload))
            if item.last_upload
            else t("clients.no_files"),
            t("clients.last_backup", date=_date(item.last_backup))
            if item.last_backup
            else t("clients.never_backed_up"),
        ]
        if item.last_close_minutes is not None:
            lines.append(t("clients.last_close", time=_time(item.last_close_minutes)))
        if item.last_month and item.net_sales is not None:
            lines.insert(
                1,
                t("clients.sales", month=month_name(item.last_month), amount=money(item.net_sales)),
            )
        check = item.control
        if check and item.state == ClientState.READY:
            key = "control.matched" if check.matches else "control.pending"
            lines.append(t(key, month=month_name(check.month)))
            if check.quiet_days and not check.matches:
                lines.append(quiet_text(check))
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
        _draw_close(client, item, buttons)
        if item.files:
            buttons.download_button(
                t("clients.backup"),
                lambda: client.backup(item.company_id),
                file_name=f"{item.company_id}.zip",
                mime="application/zip",
                on_click="ignore",
                key=f"backup_{item.company_id}",
                icon=":material/download:",
                help=t("clients.backup_help"),
            )
        result = st.session_state.get(_CLOSED, {}).get(item.company_id)
        if item.state == ClientState.CUT and item.last_day:
            st.warning(t("clients.cut", date=item.last_day.strftime("%d/%m/%Y")))
        elif item.state == ClientState.MISMATCH and check:
            st.warning(f"{difference_text(check)} {t('clients.mismatch')}")
        elif result:
            _draw_result(result)
        if result:
            draw_left_out(item.company_id)
        if item.last_upload:
            _draw_retention(item.last_upload)


def _reports(client: ApiClient, ready: list[ClientSummary]) -> bytes:
    """One zip with the one-page report and the Excel of every closed client."""
    settings = get_settings()
    day = brief_file_day(settings.validation.timezone).isoformat()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for item in ready:
            company = item.company_id
            status = client.model_status(company)
            build = status.current
            if build is None:
                continue
            profile = report_profile(client, company)
            brief = build_brief(
                build,
                business=profile.name,
                t=t,
                currency=settings.currency_symbol,
                timezone=settings.validation.timezone,
                color=profile.color,
                control=status.control,
            )
            folder = f"{company}/"
            archive.writestr(folder + t("numbers.brief_file", company=company, day=day), brief)
            excel = excel_report(company, build, status.control)
            archive.writestr(folder + t("numbers.report_file", company=company, day=day), excel)
    return buffer.getvalue()


def _draw_month(client: ApiClient, clients: list[ClientSummary]) -> None:
    """How the month goes: closed, waiting for a file, with questions; and every report."""
    piles = {name: [i for i in clients if _PILE[i.state] == name] for name in _PILE.values()}
    with st.container(border=True):
        st.markdown(f":material/calendar_month: **{t('clients.month_title')}**")
        columns = st.columns(3)
        for column, name in zip(columns, ("closed", "waiting", "questions"), strict=True):
            column.metric(t(f"clients.pile.{name}"), len(piles[name]))
        ready = piles["closed"]
        day = brief_file_day(get_settings().validation.timezone).isoformat()
        st.download_button(
            t("clients.reports", count=len(ready)),
            lambda: _reports(client, ready),
            file_name=t("clients.reports_file", day=day),
            mime="application/zip",
            on_click="ignore",
            icon=":material/folder_zip:",
            type="primary",
            disabled=not ready,
            key="all_reports",
        )
        st.caption(t("clients.reports_help"))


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
    else:
        _draw_month(client, clients)
    with st.form("new_client", border=False):
        field, button = st.columns([3, 2], vertical_alignment="bottom")
        field.text_input(t("clients.new"), help=t("clients.new_help"), key=_NEW)
        button.form_submit_button(
            t("clients.create"), icon=":material/add:", on_click=_create, args=(client,)
        )
    # Always there, so the cards below keep their place when the error goes away.
    bad = st.empty()
    if st.session_state.pop(_BAD, False):
        bad.error(t("clients.new_bad"))
    for item in clients:
        _draw_client(client, item, current)
