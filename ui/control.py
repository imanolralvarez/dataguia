"""Does the month match the client's own register? The number to type, and the answer."""

import datetime as dt

import streamlit as st

from charts import money
from dataguia.api.client import ApiClient, ApiError
from dataguia.modeling.gold_models import ControlCheck
from texts import error_text, month_name, plain, t


def day_ranges(days: list[dt.date]) -> str:
    """Days of one month, joining the ones in a row: '3, 14-17'."""
    runs: list[list[int]] = []
    for day in days:
        if runs and day.day == runs[-1][-1] + 1:
            runs[-1].append(day.day)
        else:
            runs.append([day.day])
    return ", ".join(f"{run[0]}-{run[-1]}" if len(run) > 1 else str(run[0]) for run in runs)


def answer_text(check: ControlCheck, prefix: str) -> str:
    """Both amounts and whether they match, in the words of ``<prefix>ok`` or ``differs``."""
    return t(
        f"{prefix}ok" if check.matches else f"{prefix}differs",
        month=month_name(check.month),
        control=plain(money(check.control or 0)),
        report=plain(money(check.report)),
        difference=plain(money(abs(check.difference or 0))),
    )


def difference_text(check: ControlCheck) -> str:
    """How far apart they are, and where to look."""
    days = check.quiet_days
    reason = t(f"control.reason.{check.reason}", count=len(days), days=day_ranges(days))
    return f"{answer_text(check, 'control.')} {reason}"


def quiet_text(check: ControlCheck) -> str:
    """The days the file may lack, while nobody has compared the month."""
    days = check.quiet_days
    month = month_name(check.month)
    return t("control.quiet", count=len(days), days=day_ranges(days), month=month)


def draw_control(client: ApiClient, company: str, check: ControlCheck) -> None:
    """In "Your numbers": type what the register says and see whether it matches."""
    month = month_name(check.month)
    # Not as the field's default: a field with one can't be emptied to take the number back.
    st.session_state.setdefault(field := f"control_{company}", check.control)
    title = t("control.matched", month=month) if check.matches else t("control.title")
    with st.expander(title, icon=":material/balance:", expanded=check.matches is False):
        st.caption(t("control.help", month=month))
        with st.form(f"control_form_{company}", border=False):
            total = st.number_input(
                t("control.field", month=month),
                value=None,
                step=0.01,
                format="%.2f",
                key=field,
            )
            save = st.form_submit_button(t("control.compare"), key=f"control_save_{company}")
        if check.matches:
            st.success(answer_text(check, "control."))
        elif check.matches is False:
            st.warning(difference_text(check))
        elif check.quiet_days:
            st.caption(quiet_text(check))
        if not save:
            return
        try:
            client.note_control(company, check.month, total)
        except ApiError as error:
            st.error(error_text(error))
        else:
            st.rerun()
