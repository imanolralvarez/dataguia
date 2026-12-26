"""The three steps of the flow and how to move between them."""

import streamlit as st

from texts import t

STEPS = ("upload", "review", "numbers")
FOR_CLIENT = ("ask", "owner")
"""Screens that can be shown to the owner of the business."""
_PAGES = "_pages"
_LAST_PAGE = "_last_page"
_FIELDS = "_sidebar_fields"
_OPENED = "_screens_opened"
# Streamlit keeps the scroll of the screen before. A fixed script: only a counter goes in.
# It scrolls again for a moment, because the old screen is still drawn while the new loads.
SCROLL_UP = (
    "<script>(() => {{"
    "const opened = {opened};"
    "const up = () => document.querySelector('.stMain')?.scrollTo(0, 0);"
    "for (const wait of [0, 100, 300, 700, 1500]) {{ setTimeout(up, wait); }}"
    "}})();</script>"
)


def keep_fields(*keys: str) -> None:
    """Bring back the sidebar's fields after a button opened another screen.

    ``st.switch_page`` forgets every field, also those outside the page: the client being
    worked on went back to the first one. Call it before drawing them.
    """
    kept: dict[str, object] = st.session_state.setdefault(_FIELDS, {})
    for key in keys:
        if key in st.session_state:
            kept[key] = st.session_state[key]
        elif key in kept:
            st.session_state[key] = kept[key]


def register(pages: dict[str, st.Page]) -> None:
    """Remember the screens of this session, so any of them can open another one."""
    st.session_state[_PAGES] = pages


def go_to(name: str) -> None:
    """Open another screen."""
    st.switch_page(st.session_state[_PAGES][name])


def link_to(name: str, label: str) -> None:
    """Link to another screen."""
    st.page_link(st.session_state[_PAGES][name], label=label, icon=":material/arrow_forward:")


def draw_steps() -> None:
    """The three steps, always visible. Streamlit's own menu hides in narrow windows."""
    links = st.container(horizontal=True)
    for index, name in enumerate(STEPS, start=1):
        links.page_link(st.session_state[_PAGES][name], label=f"{index}. {t(f'steps.{name}')}")


def start_at_top(page: str) -> bool:
    """A screen just opened starts at its top, where its title is. Says if it scrolled."""
    # Its place stays taken after the scroll. If it went away, everything below would move one
    # place up, and the window open on one client would jump to the next one.
    place = st.empty()
    if st.session_state.get(_LAST_PAGE) == page:
        return False
    st.session_state[_LAST_PAGE] = page
    # Streamlit doesn't redraw an element equal to the one before, so each one is different.
    opened = st.session_state.get(_OPENED, 0) + 1
    st.session_state[_OPENED] = opened
    place.html(SCROLL_UP.format(opened=int(opened)), unsafe_allow_javascript=True)
    return True


def draw_empty(icon: str, key: str, page: str, button: str) -> None:
    """A screen with nothing yet: what it will show, and one button to what is missing."""
    with st.container(border=True):
        st.markdown(f"{icon} **{t(f'empty.{key}_title')}**")
        st.write(t(f"empty.{key}"))
        if st.button(
            t(button), key=f"empty_{key}", type="primary", icon=":material/arrow_forward:"
        ):
            go_to(page)


def draw_menu() -> None:
    """Everything that is not a step: first what is for the client, then the tools."""
    pages: dict[str, st.Page] = st.session_state[_PAGES]
    if "clients" in pages:
        st.page_link(pages["clients"])
    st.caption(t("steps.menu_client"))
    for name in FOR_CLIENT:
        st.page_link(pages[name])
    st.caption(t("steps.menu_tools"))
    for name, page in pages.items():
        if name not in (*STEPS, *FOR_CLIENT, "clients"):
            st.page_link(page)


def draw_header(step: str) -> None:
    """Title with the progress, also for people who use a screen reader."""
    number = STEPS.index(step) + 1
    st.title(t("steps.title", number=number, total=len(STEPS), name=t(f"steps.{step}")))
    st.write(t(f"steps.{step}_help"))
