"""The three steps of the flow and how to move between them."""

import streamlit as st

from texts import t

STEPS = ("upload", "review", "numbers")
_PAGES = "_pages"


def register(pages: dict[str, st.Page]) -> None:
    """Remember the screens of this session, so any of them can open another one."""
    st.session_state[_PAGES] = pages


def go_to(name: str) -> None:
    """Open another screen."""
    st.switch_page(st.session_state[_PAGES][name])


def link_to(name: str, label: str) -> None:
    """Link to another screen."""
    st.page_link(st.session_state[_PAGES][name], label=label, icon=":material/arrow_forward:")


def draw_header(step: str) -> None:
    """Title with the progress, also for people who use a screen reader."""
    number = STEPS.index(step) + 1
    st.title(t("steps.title", number=number, total=len(STEPS), name=t(f"steps.{step}")))
    st.write(t(f"steps.{step}_help"))
