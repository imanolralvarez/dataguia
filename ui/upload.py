"""Step 1: drop the files. They are read as soon as they arrive."""

from pathlib import Path

import streamlit as st

from dataguia.api.client import ApiClient, ApiError
from dataguia.settings import get_settings
from protection import people_checkbox, remember_left_out
from steps import draw_header, go_to, link_to
from texts import error_text, plain, private_text, t, table_name

_ROUND = "upload_round"
_ERRORS = "upload_errors"
# A small grocery store, made up, so anyone can try the app without their own file.
SAMPLE = Path(__file__).resolve().parent / "assets" / "ejemplo_abarroteria.xlsx"
_STEPS = (
    ("upload", ":material/upload_file:"),
    ("review", ":material/fact_check:"),
    ("numbers", ":material/monitoring:"),
)


def _read_files(
    client: ApiClient,
    company: str,
    files: list[tuple[str, bytes]],
    *,
    without_people: bool = False,
) -> list[str]:
    """Upload every file and diagnose them. Return the errors, already translated."""
    errors: list[str] = []
    dropped: dict[str, None] = {}
    loaded = 0
    with st.status(t("upload.working"), expanded=True) as status:
        for file_name, content in files:
            name = plain(file_name)
            try:
                result = client.upload(company, file_name, content, without_people=without_people)
            except ApiError as error:
                errors.append(f"{name}: {error_text(error)}")
            else:
                loaded += 1
                dropped |= dict.fromkeys(result.dropped)
                st.write(t("upload.success", name=name, count=len(result.tables)))
        if loaded:
            remember_left_out(company, list(dropped))
            st.write(t("upload.diagnosing"))
            # The diagnosis stays in the API's memory, so the next screen opens fast.
            client.review(company)
        status.update(state="error" if errors else "complete")
    return errors


def _finish(errors: list[str], round_number: int) -> None:
    # A new key empties the widget, so the same files are never read twice.
    st.session_state[_ROUND] = round_number + 1
    st.session_state[_ERRORS] = errors
    if errors:
        st.rerun()
    go_to("review")


def _draw_how_it_works() -> None:
    """The three steps, so a first visit knows what will happen."""
    columns = st.columns(3)
    for column, (step, icon) in zip(columns, _STEPS, strict=True):
        with column.container(border=True, height="stretch"):
            st.markdown(f"{icon} **{t(f'upload.how_{step}_title')}**")
            st.caption(t(f"upload.how_{step}"))


def _draw_sample_first() -> bool:
    """The public demo: what most visitors came for, before anything else."""
    with st.container(border=True):
        st.markdown(f"**{t('upload.sample_first_title')}**")
        st.write(t("upload.sample_first"))
        return st.button(
            t("upload.sample"), key="try_sample", icon=":material/storefront:", type="primary"
        )


def draw_upload(client: ApiClient, company: str, *, first_visit: bool) -> None:
    """Draw the whole screen. Who already has numbers starts there."""
    if first_visit and client.model_status(company).current:
        go_to("numbers")
    draw_header("upload")
    for error in st.session_state.pop(_ERRORS, []):
        st.error(error)
    tables = client.list_tables(company)
    demo = get_settings().demo.enabled
    round_number = st.session_state.setdefault(_ROUND, 0)
    if not tables and demo and _draw_sample_first():
        _finish(_read_files(client, company, [(SAMPLE.name, SAMPLE.read_bytes())]), round_number)
    if not tables:
        st.subheader(t("upload.hero"), anchor=False)
        st.caption(t("upload.hero_sub"))
        _draw_how_it_works()
    if not tables and not demo:
        sample = st.container(horizontal=True, vertical_alignment="center")
        sample.caption(t("upload.sample_help"))
        clicked = sample.button(
            t("upload.sample"), key="try_sample", icon=":material/storefront:", type="primary"
        )
        if clicked:
            content = SAMPLE.read_bytes()
            _finish(_read_files(client, company, [(SAMPLE.name, content)]), round_number)
    with st.container(border=True):
        st.write(t("upload.instructions"))
        # A key of its own: unticked for one client is not unticked for the next one.
        without_people = people_checkbox(f"upload_without_people_{company}")
        files = st.file_uploader(
            t("upload.label"),
            # An old .xls can't be read, but then the app says how to fix it, in plain words.
            type=["xlsx", "csv", "json", "xls"],
            accept_multiple_files=True,
            key=f"files_{round_number}",
        )
        st.caption(f":material/lock: {private_text('upload.private')}")
    if files:
        read = [(f.name, f.getvalue()) for f in files]
        _finish(_read_files(client, company, read, without_people=without_people), round_number)
    if not tables:
        return
    names = ", ".join(table_name(table.name) for table in tables)
    st.write(t("upload.have", names=names))
    link_to("review", t("upload.continue"))
