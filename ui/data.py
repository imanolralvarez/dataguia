"""Your data: what is kept, where, and how to take all of it with you."""

import streamlit as st

from dataguia.api.client import ApiClient
from dataguia.regional import local_day
from dataguia.settings import get_settings
from texts import t


def draw_data(client: ApiClient, company: str) -> None:
    """Draw the whole screen."""
    st.title(t("data_page.title"))
    st.write(t("data_page.intro"))
    tables = client.list_tables(company)
    if not tables:
        st.info(t("upload.empty"))
        return
    files, sheets, rows = st.columns(3)
    files.metric(t("data_page.files"), len({table.file_id for table in tables}), border=True)
    sheets.metric(t("data_page.tables"), len(tables), border=True)
    rows.metric(t("data_page.rows"), f"{sum(table.row_count for table in tables):,}", border=True)

    with st.container(border=True):
        st.markdown(f":material/cloud_download: **{t('data_page.backup_title')}**")
        st.write(t("data_page.backup_help"))
        day = local_day(timezone=get_settings().validation.timezone).isoformat()
        # The zip is made only when the person asks for it.
        st.download_button(
            t("data_page.download"),
            lambda: client.backup(company),
            file_name=f"DataGuia-{company}-{day}.zip",
            mime="application/zip",
            icon=":material/download:",
            type="primary",
            on_click="ignore",
        )
        st.caption(t("data_page.backup_contents"))

    with st.expander(f":material/bar_chart: {t('data_page.powerbi_title')}"):
        st.markdown(t("data_page.powerbi_steps"))
    with st.expander(f":material/lock: {t('data_page.where_title')}"):
        st.markdown(t("data_page.where"))
