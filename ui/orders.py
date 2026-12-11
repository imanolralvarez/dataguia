"""What to order and how much, what to expect next month, and which products matter most."""

import streamlit as st

from charts import money
from dataguia.analytics.forecast import Forecast, forecast
from dataguia.modeling.gold_models import GoldBuildInfo
from texts import month_name, t


def _draw_outlook(build: GoldBuildInfo, expected: Forecast | None) -> None:
    """Next month's sales and how concentrated the sales are, side by side."""
    left, right = st.columns(2)
    if expected:
        left.metric(
            t("orders.forecast", month=month_name(expected.month)),
            money(expected.value),
            help=t(f"orders.forecast_help.{expected.method}", tested=expected.tested),
            border=True,
        )
        left.caption(t("orders.range", low=money(expected.low), high=money(expected.high)))
    if build.abc:
        right.metric(
            t("orders.abc", count=build.abc.a_products, total=build.abc.products),
            f"{build.abc.a_share:.0%}",
            help=t("orders.abc_help"),
            border=True,
        )
        right.caption(", ".join(build.abc.a_names))


def _draw_list(build: GoldBuildInfo) -> None:
    if not build.orders:
        st.caption(t("orders.none"))
        return
    rows = [
        {
            t("orders.product"): line.product,
            t("orders.class"): line.abc,
            t("orders.stock"): line.stock,
            t("orders.days_left"): line.days_left,
            t("orders.units"): line.units,
            t("orders.cost"): None if line.cost is None else money(line.cost),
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
    expected = forecast(months)
    has_stock = "fact_stock" in build.tables
    if not (expected or build.abc or has_stock):
        return
    st.subheader(f":material/shopping_cart: {t('orders.title')}")
    if expected or build.abc:
        _draw_outlook(build, expected)
    if has_stock:
        _draw_list(build)
