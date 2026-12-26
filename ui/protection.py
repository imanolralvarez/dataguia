"""Data protection: the notice anyone can read, and what the operator has to take care of."""

import streamlit as st

from dataguia.api.client import ApiClient
from dataguia.settings import ProviderKind, get_settings
from texts import plain, private_text, provider_name, t, table_name

_SECTIONS = ("what", "why", "where", "who", "ai", "time", "rights")
_LEFT_OUT = "_people_left_out"
"""Company -> the columns about people that its last upload did not store."""


def _ai_text() -> str:
    llm = get_settings().llm
    if llm.provider is ProviderKind.NONE:
        return t("protection.ai_off")
    if llm.is_local:
        return t("protection.ai")
    return t("protection.ai_remote", provider=provider_name(llm.provider))


def draw_notice(*, signing_in: bool = False) -> None:
    """The privacy notice, in plain words. It changes with where the app runs.

    Only a server asks for a password, so whoever is signing in is looking at one.
    """
    contact = get_settings().privacy
    for section in _SECTIONS:
        st.markdown(f"**{t(f'protection.{section}_title')}**")
        if section == "where":
            server = t("protection.where_server")
            st.markdown(server if signing_in else private_text("protection.where"))
        elif section == "ai":
            st.markdown(_ai_text())
        else:
            st.markdown(t(f"protection.{section}"))
    if contact.responsible and contact.contact:
        name, where = plain(contact.responsible), plain(contact.contact)
        st.markdown(t("protection.contact", name=name, contact=where))
    else:
        st.markdown(t("protection.no_contact"))


def personal_names(client: ApiClient, company: str) -> dict[str, list[str]]:
    """Personal columns by table. Asked again only when there are other tables."""
    tables = tuple(table.id for table in client.list_tables(company))
    cached = st.session_state.get("_personal")
    if cached and cached[0] == (company, tables):
        found: dict[str, list[str]] = cached[1]
        return found
    found = {item.table: item.columns for item in client.personal_data(company)}
    st.session_state["_personal"] = ((company, tables), found)
    return found


def people_checkbox(key: str) -> bool:
    """Whether to leave out the columns about people before anything is stored. On at first."""
    return st.checkbox(
        t("upload.without_people"), value=True, key=key, help=t("upload.without_people_help")
    )


def remember_left_out(company: str, columns: list[str]) -> None:
    """Uploading opens another screen at once, so that one says what was not stored."""
    st.session_state.setdefault(_LEFT_OUT, {})[company] = columns


def draw_left_out(company: str) -> None:
    """The columns the last upload did not store, if there were any."""
    if columns := st.session_state.get(_LEFT_OUT, {}).get(company):
        names = ", ".join(plain(column) for column in columns)
        st.caption(f":material/shield_person: {t('upload.people_left_out', columns=names)}")


def draw_personal_hint(client: ApiClient, company: str) -> None:
    """One line where the files are reviewed, only if they bring data about people."""
    found = personal_names(client, company)
    if found:
        names = dict.fromkeys(plain(name) for columns in found.values() for name in columns)
        with st.expander(t("protection.hint_title"), icon=":material/shield_person:"):
            st.write(t("protection.hint", columns=", ".join(names)))


def draw_protection(client: ApiClient, company: str) -> None:
    """Draw the whole screen, for the operator."""
    st.title(t("protection.title"))
    st.write(t("protection.intro"))
    settings = get_settings()
    if not settings.demo.enabled:
        if not (settings.privacy.responsible and settings.privacy.contact):
            st.warning(t("protection.set_contact"), icon=":material/contact_mail:")
        st.subheader(t("protection.found_title"))
        found = personal_names(client, company)
        if not found:
            st.write(t("protection.found_none"))
        for table, columns in found.items():
            names = ", ".join(plain(name) for name in columns)
            st.markdown(f"- **{table_name(table)}:** {names}")
        if found:
            st.write(t("protection.found"))
        st.subheader(t("protection.duties_title"))
        st.markdown(t("protection.duties"))
        st.caption(t("protection.lawyer"))
    st.subheader(t("protection.notice_title"))
    with st.container(border=True):
        draw_notice()
