"""Your data: what is kept, where, and how to take all of it with you."""

import streamlit as st

from dataguia.api.client import ApiClient, ApiError
from dataguia.regional import local_day
from dataguia.settings import get_settings
from dataguia.storage.profile import BRAND_COLORS, MAX_NAME, Profile
from texts import error_text, plain, private_text, t, translate_uploader


def default_name(company: str) -> str:
    """The company's id as a name, until the person writes the real one."""
    if get_settings().demo.enabled:
        return t("demo.business")
    return company.replace("-", " ").replace("_", " ").strip().title()


def report_profile(client: ApiClient, company: str) -> Profile:
    """Name and color of the client's report: saved, or made from the company's id."""
    saved = client.profile(company)
    return saved or Profile(name=default_name(company) or "?", color=BRAND_COLORS[0])


def _draw_profile(client: ApiClient, company: str) -> None:
    """The name and color the client's report carries."""
    current = report_profile(client, company)
    with st.container(border=True), st.form(f"profile_{company}", border=False):
        st.markdown(f":material/badge: **{t('profile.title')}**")
        st.caption(t("profile.help"))
        name = st.text_input(t("profile.name"), value=current.name, max_chars=MAX_NAME)
        # The names themselves are the options: the test runner can't see a format_func.
        names = {t(f"profile.colors.{c.lstrip('#').lower()}"): c for c in BRAND_COLORS}
        chosen = st.radio(
            t("profile.color"),
            list(names),
            index=BRAND_COLORS.index(current.color),
            horizontal=True,
        )
        color = names[chosen] if chosen else current.color
        if st.form_submit_button(t("profile.save"), type="primary"):
            try:
                client.save_profile(company, Profile(name=name, color=color))
            except (ApiError, ValueError) as error:
                st.error(error_text(error) if isinstance(error, ApiError) else t("profile.bad"))
            else:
                st.toast(t("profile.saved"))


def draw_data(client: ApiClient, company: str) -> None:
    """Draw the whole screen."""
    st.title(t("data_page.title"))
    st.write(t("data_page.intro"))
    tables = client.list_tables(company)
    if not tables:
        st.info(t("upload.empty"))
        if not get_settings().demo.enabled:
            _draw_restore(client, company)
        return
    files, sheets, rows = st.columns(3)
    files.metric(t("data_page.files"), len({table.file_id for table in tables}), border=True)
    sheets.metric(t("data_page.tables"), len(tables), border=True)
    rows.metric(t("data_page.rows"), f"{sum(table.row_count for table in tables):,}", border=True)
    _draw_profile(client, company)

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
        st.warning(t("data_page.backup_lock"), icon=":material/lock:")
        st.caption(t("data_page.backup_contents"))

    _draw_warehouse(client, company)

    with st.expander(f":material/bar_chart: {t('data_page.powerbi_title')}"):
        st.markdown(t("data_page.powerbi_steps"))
    with st.expander(f":material/lock: {t('data_page.where_title')}"):
        st.markdown(private_text("data_page.where"))
    _draw_delete(client, company)


def _draw_restore(client: ApiClient, company: str) -> None:
    """Bring a backup back. Only shown while the company is empty."""
    with st.container(border=True, key="restore_box"):
        translate_uploader(get_settings().max_company_mb, ".st-key-restore_box")
        st.markdown(f":material/settings_backup_restore: **{t('data_page.restore_title')}**")
        st.write(t("data_page.restore_help"))
        upload = st.file_uploader(
            t("data_page.restore_file"),
            type="zip",
            key=f"restore_{company}",
            # A backup holds the whole company, not one file: the company's limit applies.
            max_upload_size=get_settings().max_company_mb,
        )
        clicked = st.button(
            t("data_page.restore_button", company=plain(company)),
            key="restore_company",
            type="primary",
            disabled=upload is None,
            icon=":material/settings_backup_restore:",
        )
        if not clicked or upload is None:
            return
        try:
            with st.spinner(t("data_page.restoring")):
                result = client.restore(company, upload.getvalue())
        except ApiError as error:
            st.error(error_text(error))
            return
        st.toast(t("data_page.restored", files=result.files, tables=result.tables))
        st.rerun()


def _draw_delete(client: ApiClient, company: str) -> None:
    """Delete everything of the company, for good. It asks for its name first."""
    with st.expander(f":material/delete_forever: {t('data_page.delete_title')}"):
        st.warning(t("data_page.delete_warning", company=plain(company)))
        typed = st.text_input(
            t("data_page.delete_confirm", company=plain(company)), key=f"delete_{company}"
        )
        clicked = st.button(
            t("data_page.delete_button"),
            key="delete_company",
            type="primary",
            disabled=typed != company,
            icon=":material/delete_forever:",
        )
        if not clicked:
            return
        try:
            client.delete_company(company, typed)
        except ApiError as error:
            st.error(error_text(error))
            return
        st.toast(t("data_page.deleted", company=plain(company)))
        st.rerun()


def _draw_warehouse(client: ApiClient, company: str) -> None:
    """Send the model to the business's own database, if there is one."""
    status = client.warehouse(company)
    with st.container(border=True):
        st.markdown(f":material/database: **{t('data_page.warehouse_title')}**")
        if not status.configured:
            st.write(t("data_page.warehouse_none"))
            with st.expander(t("data_page.warehouse_how_title")):
                st.markdown(t("data_page.warehouse_how"))
            return
        st.write(
            t(
                "data_page.warehouse_ready",
                target=plain(status.target or ""),
                schema=plain(status.schema_name),
            )
        )
        if not client.model_status(company).current:
            st.info(t("numbers.none"))
            return
        if st.button(t("data_page.warehouse_send"), key="send_warehouse", icon=":material/upload:"):
            try:
                with st.spinner(t("data_page.warehouse_sending")):
                    result = client.publish_warehouse(company)
            except ApiError as error:
                st.error(error_text(error))
            else:
                rows = sum(result.tables.values())
                st.success(
                    t("data_page.warehouse_done", tables=len(result.tables), rows=f"{rows:,}")
                )
