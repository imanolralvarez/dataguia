"""AI explanation of a table, inside the advisor tab."""

import streamlit as st

from dataguia.advisor.explain import Explanation
from dataguia.api.client import ApiClient, ApiError
from dataguia.settings import Locale
from dataguia.storage.uploads import TableInfo
from texts import error_text, plain, provider_name, t


def _draw_explanation(explanation: Explanation) -> None:
    # The model read the user's files, so its text is escaped like any other data.
    st.write(plain(explanation.summary))
    if explanation.columns:
        with st.expander(t("ai.columns")):
            for column in explanation.columns:
                st.write(f"**{plain(column.name)}**: {plain(column.meaning)}")
    st.write(f"**{t('ai.questions')}**")
    for question in explanation.questions:
        st.write(f"- {plain(question)}")
    for item in explanation.recommendations:
        kind = t("advisor.recommendation", kind=t(f"kinds.{item.kind}"))
        st.write(f"**{kind}**: {plain(item.reason)}")
    st.caption(t("ai.warning"))


def draw_explanation(client: ApiClient, company: str, tables: list[TableInfo]) -> None:
    """Draw the AI section. Without AI it only says how to turn it on."""
    st.subheader(t("ai.title"))
    status = client.ai_status()
    if not status.ready:
        st.info(t(f"errors.ai_{status.problem}"))
        return
    names = {table.id: table.name for table in reversed(tables)}
    table = st.selectbox(t("tables.label"), list(names), format_func=names.get, key="ai_table")
    privacy = "ai.privacy" if status.local else "ai.privacy_remote"
    provider = provider_name(status.provider)
    st.caption(t(privacy, model=plain(status.model), provider=provider))
    if status.local:
        mask = st.checkbox(t("ai.mask"), value=True, key="ai_mask", help=t("ai.mask_help"))
    else:
        mask = True
        st.caption(t("ai.mask_forced"))
    key = f"explanation_{company}_{table}_{st.session_state.locale}"
    if st.button(t("ai.button"), key="ai_button", type="primary"):
        try:
            with st.spinner(t("ai.working")):
                language = Locale(st.session_state.locale)
                st.session_state[key] = client.explain(company, table, language, mask)
        except ApiError as error:
            st.error(error_text(error))
    if key in st.session_state:
        _draw_explanation(st.session_state[key])
