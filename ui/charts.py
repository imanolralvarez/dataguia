"""The charts of "Your numbers". They only draw what the API already calculated."""

from collections.abc import Sequence

import pandas  # noqa: F401  # Whole before the first chart: plotly doesn't wait for it.
import plotly.graph_objects as go
import streamlit as st

from dataguia.modeling.charts import ChartData
from dataguia.settings import get_settings
from texts import month_name, t

BRAND = "#0B6E79"
ACCENT = "#F2A65A"
GRID = "#E2E8EE"
TEXT = "#1B2733"
MUTED = "#5B6B7A"
HEIGHT = 320
BAR_HEIGHT = 34
MIN_HEIGHT = 160
# Long product names are cut, so every bar keeps the same room.
MAX_LABEL = 28


def money(value: float) -> str:
    """An amount with the business's currency symbol."""
    return f"{get_settings().currency_symbol} {value:,.2f}"


def _short(label: str) -> str:
    return label if len(label) <= MAX_LABEL else label[: MAX_LABEL - 1] + "…"


def _layout(figure: go.Figure, *, money_axis: str | None, height: int = HEIGHT) -> go.Figure:
    symbol = get_settings().currency_symbol
    figure.update_layout(
        height=height,
        margin={"l": 8, "r": 8, "t": 8, "b": 8},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": TEXT, "size": 13},
        showlegend=False,
        hoverlabel={"bgcolor": "#FFFFFF", "bordercolor": GRID, "font": {"color": TEXT}},
    )
    grid = {"showgrid": True, "gridcolor": GRID, "zeroline": False, "tickfont": {"color": MUTED}}
    plain = {"showgrid": False, "zeroline": False, "tickfont": {"color": MUTED}}
    if money_axis == "y":
        figure.update_yaxes(tickprefix=f"{symbol} ", separatethousands=True, **grid)
        figure.update_xaxes(**plain)
    elif money_axis == "x":
        figure.update_xaxes(tickprefix=f"{symbol} ", separatethousands=True, **grid)
        figure.update_yaxes(**plain)
    else:
        figure.update_xaxes(**grid)
        figure.update_yaxes(**plain)
    return figure


def _line(chart: ChartData) -> go.Figure:
    hover = f"%{{x}}<br>{get_settings().currency_symbol} %{{y:,.2f}}<extra></extra>"
    figure = go.Figure(
        go.Scatter(
            x=[month_name(label) for label in chart.labels],
            y=chart.values,
            mode="lines+markers",
            line={"color": BRAND, "width": 3, "shape": "spline", "smoothing": 0.6},
            marker={"size": 8, "color": BRAND, "line": {"color": "#FFFFFF", "width": 2}},
            fill="tozeroy",
            fillcolor="rgba(11, 110, 121, 0.08)",
            hovertemplate=hover,
            # The first and last months sit on the edge: without this, half a dot is cut.
            cliponaxis=False,
        )
    )
    figure.update_xaxes(type="category")
    return _layout(figure, money_axis="y")


def _bars(chart: ChartData) -> go.Figure:
    # Largest on top: horizontal bars read like a ranking.
    labels = [_short(label) for label in reversed(chart.labels)]
    values = list(reversed(chart.values))
    colors = [BRAND] * len(values)
    if colors:
        colors[-1] = ACCENT
    if chart.money:
        text = [money(value) for value in values]
        hover = f"%{{customdata}}<br>{get_settings().currency_symbol} %{{x:,.2f}}<extra></extra>"
    else:
        text = [f"{value:,.0f}" for value in values]
        hover = "%{customdata}<br>%{x:,.0f}<extra></extra>"
    if chart.id == "days_of_stock":
        # No days left is the most urgent line: it says so instead of an empty bar.
        text = [t("charts.out_of_stock") if value <= 0 else f"{value:,.0f}" for value in values]
    # A bar too short to hold its number shows it outside, so nothing goes unseen.
    widest = max((abs(value) for value in values), default=0)
    positions = ["inside" if widest and abs(v) > widest * 0.25 else "outside" for v in values]
    figure = go.Figure(
        go.Bar(
            x=values,
            y=labels,
            orientation="h",
            marker={"color": colors, "cornerradius": 4},
            text=text,
            textposition=positions,
            cliponaxis=False,
            # White on orange is too faint to read.
            insidetextfont={"color": [TEXT if c == ACCENT else "#FFFFFF" for c in colors]},
            outsidetextfont={"color": TEXT},
            customdata=list(reversed(chart.labels)),
            hovertemplate=hover,
        )
    )
    # Each bar keeps the same thickness, whether there are 2 or 10.
    height = max(MIN_HEIGHT, 50 + BAR_HEIGHT * len(values))
    return _layout(figure, money_axis="x" if chart.money else None, height=height)


def draw_chart(chart: ChartData) -> None:
    """One chart with its title and what it shows."""
    with st.container(border=True):
        st.markdown(f"**{t(f'charts.{chart.id}.title')}**")
        st.caption(t(f"charts.{chart.id}.help"))
        figure = _line(chart) if chart.kind == "line" else _bars(chart)
        if chart.left_out:
            st.caption(f":material/info: {t('charts.left_out', amount=money(chart.left_out))}")
        st.plotly_chart(
            figure,
            key=f"chart_{chart.id}",
            config={"displayModeBar": False, "responsive": True},
        )


def draw_charts(charts: Sequence[ChartData]) -> None:
    """The trend across the page, the rankings two by two."""
    by_id = {chart.id: chart for chart in charts}
    trend = by_id.pop("sales_by_month", None)
    if trend and len(trend.labels) > 1:
        draw_chart(trend)
    rest = list(by_id.values())
    for start in range(0, len(rest), 2):
        columns = st.columns(2)
        for column, chart in zip(columns, rest[start : start + 2], strict=False):
            with column:
                draw_chart(chart)
