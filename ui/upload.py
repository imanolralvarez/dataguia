"""Step 1: drop the files. They are read as soon as they arrive."""

import streamlit as st
from streamlit.runtime.uploaded_file_manager import UploadedFile

from dataguia.api.client import ApiClient, ApiError
from steps import draw_header, go_to, link_to
from texts import error_text, plain, t

_ROUND = "upload_round"
_ERRORS = "upload_errors"


def _read_files(client: ApiClient, company: str, files: list[UploadedFile]) -> list[str]:
    """Upload every file and diagnose them. Return the errors, already translated."""
    errors: list[str] = []
    loaded = 0
    with st.status(t("upload.working"), expanded=True) as status:
        for file in files:
            name = plain(file.name)
            try:
                result = client.upload(company, file.name, file.getvalue())
            except ApiError as error:
                errors.append(f"{name}: {error_text(error)}")
            else:
                loaded += 1
                st.write(t("upload.success", name=name, count=len(result.tables)))
        if loaded:
            st.write(t("upload.diagnosing"))
            # The diagnosis stays in the API's memory, so the next screen opens fast.
            client.review(company)
        status.update(state="error" if errors else "complete")
    return errors


def draw_upload(client: ApiClient, company: str, *, first_visit: bool) -> None:
    """Draw the whole screen. Who already has numbers starts there."""
    if first_visit and client.model_status(company).current:
        go_to("numbers")
    draw_header("upload")
    for error in st.session_state.pop(_ERRORS, []):
        st.error(error)
    round_number = st.session_state.setdefault(_ROUND, 0)
    st.write(t("upload.instructions"))
    files = st.file_uploader(
        t("upload.label"),
        type=["xlsx", "csv", "json"],
        accept_multiple_files=True,
        key=f"files_{round_number}",
    )
    st.caption(t("upload.original_kept"))
    if files:
        errors = _read_files(client, company, files)
        # A new key empties the widget, so the same files are never read twice.
        st.session_state[_ROUND] = round_number + 1
        st.session_state[_ERRORS] = errors
        if errors:
            st.rerun()
        go_to("review")
    tables = client.list_tables(company)
    if not tables:
        st.info(t("upload.empty"))
        return
    names = ", ".join(plain(table.name) for table in tables)
    st.write(t("upload.have", names=names))
    link_to("review", t("upload.continue"))
