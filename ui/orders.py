"""What to order and how much, what to expect next month, and which products matter most."""

import streamlit as st

from charts import money
from dataguia.analytics.forecast import Forecast, forecast
from dataguia.modeling.gold_models import GoldBuildInfo
from dataguia.regional import local_day
from dataguia.settings import get_settings
from texts import month_name, t


def _draw_outlook(build: GoldBuildInfo, expected: Forecast | None) -> None:
    """Next month's sales and how concentrated the sales are, side by side."""
    cards = [card for card in (expected, build.abc) if card]
    columns = iter(st.columns(len(cards)))
    if expected:
        left = next(columns)
        left.metric(
            t("orders.forecast", month=month_name(expected.month)),
            money(expected.value),
            help=t(f"orders.forecast_help.{expected.method}", tested=expected.tested),
            border=True,
        )
        left.caption(t("orders.range", low=money(expected.low), high=money(expected.high)))
    if build.abc:
        right = next(columns)
        right.metric(
            t("orders.abc"),
            t("orders.abc_value", count=build.abc.a_products, total=build.abc.products),
            help=t("orders.abc_help"),
            border=True,
        )
        share = f"{build.abc.a_share:.0%}"
        right.caption(t("orders.abc_names", share=share, products=", ".join(build.abc.a_names)))


def draw_list(build: GoldBuildInfo) -> None:
    """The table to send to the supplier."""
    if not build.orders:
        st.caption(t("orders.none"))
        return
    rows = [
        {
            # What to buy first: on a phone the last columns are off screen.
            t("orders.product"): line.product,
            t("orders.units"): line.units,
            t("orders.cost"): None if line.cost is None else money(line.cost),
            t("orders.stock"): line.stock,
            t("orders.days_left"): line.days_left,
            t("orders.class"): line.abc,
        }
        for line in build.orders
    ]
    st.dataframe(rows, hide_index=True, width="stretch")
    costs = [line.cost for line in build.orders if line.cost is not None]
    if costs:
        st.caption(t("orders.total", amount=money(sum(costs)), count=len(costs)))
    st.caption(t("orders.how"))


def draw_orders(build: GoldBuildInfo) -> None:
    """The section, only when there is something to show."""
    months = next((chart for chart in build.charts if chart.id == "sales_by_month"), None)
    expected = forecast(months, local_day(timezone=get_settings().validation.timezone))
    has_stock = "fact_stock" in build.tables
    if not (expected or build.abc or has_stock):
        return
    st.subheader(f":material/shopping_cart: {t('orders.title')}")
    if expected or build.abc:
        _draw_outlook(build, expected)
    if has_stock:
        draw_list(build)
