"""The client's screen: how the month went, what to do and a place to ask. Read only.

It is what the owner of the shop sees, so there are no tables, no corrections and no other
companies here. The operator's tools are in the rest of the screens.
"""

import datetime as dt

import streamlit as st

from assistant import draw_chat, sentence_text
from control import answer_text
from data import report_profile
from dataguia.agent.chat_models import Sentence
from dataguia.api.client import ApiClient
from dataguia.bi.brief import recommendations
from dataguia.bi.compare import MonthRow, month_change, month_rows
from dataguia.modeling.charts import ChartData
from dataguia.modeling.gold_models import GoldBuildInfo
from dataguia.regional import local_day
from dataguia.settings import get_settings
from model import brief_button, metric_text
from orders import draw_list
from protection import draw_notice
from texts import month_name, plain, t

PAGE = "owner"
SMALL = 0.005
"""A change that would be written as 0 %."""
_FOR_OPERATOR = "data_to_check"


def _today() -> dt.date:
    return local_day(timezone=get_settings().validation.timezone)


def _months(build: GoldBuildInfo) -> ChartData | None:
    return next((chart for chart in build.charts if chart.id == "sales_by_month"), None)


def _rows(build: GoldBuildInfo) -> tuple[str | None, list[MonthRow]]:
    """The last month with sales, against the one before when there is one."""
    if not build.by_month:
        return None, [
            MonthRow(metric=m.id, before=None, last=m.value, change=None)
            for m in build.metrics
            if m.id in ("net_sales", "gross_margin", "stock_units")
        ]
    last = max(build.by_month)
    rows = month_rows(build.by_month, _months(build), _today()) or [
        MonthRow(metric=metric, before=None, last=value, change=None)
        for metric, value in build.by_month[last].items()
    ]
    return last, rows


def _draw_numbers(build: GoldBuildInfo) -> None:
    month, rows = _rows(build)
    st.subheader(t("owner.month", month=month_name(month)) if month else t("owner.numbers"))
    if not rows:
        return
    for column, row in zip(st.columns(len(rows)), rows, strict=True):
        column.metric(
            t(f"metrics.{row.metric}.name"),
            metric_text(row.metric, row.last),
            delta=None if abs(row.change or 0) < SMALL else f"{row.change:+.0%}",
            help=t(f"metrics.{row.metric}.help"),
            border=True,
            height="stretch",
        )
    if any(row.change is not None for row in rows):
        st.caption(t("owner.compared", month=month_name(sorted(build.by_month)[-2])))
        pace = month_change(_months(build), _today())
        if pace and pace.until_day:
            day = pace.until_day
            st.caption(t("brief.pace_note", month=month_name(pace.month), day=day))


def _draw_todo(build: GoldBuildInfo) -> None:
    st.subheader(t("owner.todo"))
    # Checking the data is the operator's work, not the owner's.
    found = [item for item in recommendations(build, _today()) if item.code != _FOR_OPERATOR]
    if not found:
        st.success(t("brief.nothing"))
    for item in found:
        with st.container(border=True):
            st.markdown(sentence_text(Sentence(key=f"brief.{item.code}", params=item.params)))
    if build.orders:
        with st.expander(t("owner.orders"), icon=":material/shopping_cart:"):
            draw_list(build)


def draw_owner(client: ApiClient, company: str) -> None:
    """Draw the whole screen."""
    status = client.model_status(company)
    build, check = status.current, status.control
    profile = report_profile(client, company)
    st.title(plain(profile.name))
    if build is None:
        st.info(t("owner.empty"))
        return
    _draw_numbers(build)
    if check and check.control is not None:
        st.caption(answer_text(check, "brief.control_"))
    _draw_todo(build)
    st.subheader(t("owner.ask"))
    draw_chat(client, company)
    st.subheader(t("owner.report"))
    st.write(t("owner.report_help"))
    brief_button(company, build, profile.name, profile.color, check)
    with st.expander(t("protection.notice_title"), icon=":material/shield_person:"):
        draw_notice()
