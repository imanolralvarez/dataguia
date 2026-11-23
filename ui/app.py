"""Streamlit UI. Run with ``uv run streamlit run ui/app.py``.

Every visible text comes from ``locales/``; data always comes from the API.
"""

import streamlit as st

from dataguia.api.client import ApiClient
from dataguia.i18n import get_translator
from dataguia.settings import Locale, get_settings

settings = get_settings()
translator = get_translator()

if "locale" not in st.session_state:
    st.session_state.locale = settings.default_locale.value


def t(key: str, **params: object) -> str:
    """Translate into the language the user picked."""
    return translator.t(key, st.session_state.locale, **params)


st.set_page_config(page_title=t("app.title"), page_icon="📊")

with st.sidebar:
    st.selectbox(
        t("language.label"),
        options=[locale.value for locale in Locale],
        format_func=lambda code: t(f"language.{code}"),
        key="locale",
    )

st.title(t("app.title"))
st.write(t("app.tagline"))

st.subheader(t("health.title"))
if st.button(t("health.check_button")) or "health" not in st.session_state:
    st.session_state.health = ApiClient(settings.api_base_url).health()

# Keep the last result so it stays visible when the page redraws (e.g. after a language change).
health = st.session_state.health
if health is None:
    st.error(t("health.api_down", url=settings.api_base_url))
else:
    st.success(t("health.api_ok"))
    st.caption(t("health.version", version=health.version))
