"""The monthly report for the client: numbers, and what to do about them."""

import datetime as dt

import pytest

from dataguia.bi.brief import Recommendation, build_brief, recommendations
from dataguia.i18n import get_translator
from dataguia.modeling.charts import ChartData
from dataguia.modeling.gold_models import GoldBuildInfo, MetricValue, QualityResult
from dataguia.settings import Locale


def _chart(id_: str, labels: list[str], values: list[float], money: bool = True) -> ChartData:
    return ChartData(id=id_, kind="bar", money=money, labels=labels, values=values, sql="SELECT 1")


def _build(**changes: object) -> GoldBuildInfo:
    values: dict[str, object] = {
        "built_at": dt.datetime(2026, 11, 29, 4, 30, tzinfo=dt.UTC),
        "published": True,
        "stock_date": dt.date(2026, 11, 28),
        "tables": {"fact_sales": 3},
        "tests": [
            QualityResult(
                code="date_range",
                table="fact_sales",
                column="date",
                blocking=False,
                passed=False,
                failed_rows=1,
            )
        ],
        "metrics": [
            MetricValue(id="net_sales", value=2092.2, sql="", columns=[]),
            MetricValue(id="average_ticket", value=11.37, sql="", columns=[]),
        ],
        "dictionary": [],
        "charts": [
            ChartData(
                id="sales_by_month",
                kind="line",
                money=True,
                labels=["2026-01", "2026-02", "2026-03"],
                values=[800.0, 740.0, 552.2],
                sql="",
            ),
            _chart("top_products", ["Arroz <b>5 lb</b>", "Aceite"], [507.0, 459.2]),
            _chart("days_of_stock", ["Azúcar", "Jabón", "Aceite", "Atún"], [0, 0, 5, 30], False),
            _chart("idle_stock", ["Café", "Sal"], [120.5, 30.0]),
        ],
    }
    values.update(changes)
    return GoldBuildInfo(**values)  # type: ignore[arg-type]


def _codes(build: GoldBuildInfo) -> dict[str, Recommendation]:
    return {r.code: r for r in recommendations(build)}


def test_what_to_do_comes_from_fixed_rules() -> None:
    found = _codes(_build())
    # Out of stock first: it's money lost today.
    assert list(found)[0] == "restock_now"
    assert found["restock_now"].params["products"] == "Azúcar, Jabón"
    assert found["restock_soon"].params["products"] == "Aceite"
    assert found["idle_money"].params["amount"] == 150.5
    assert found["idle_money"].params["products"] == "Café, Sal"
    assert found["sales_down"].params["percent"] == 25
    assert found["top_product"].params["share"] == 24
    assert "data_to_check" in found


def test_good_news_is_said_too() -> None:
    months = ChartData(
        id="sales_by_month",
        kind="line",
        money=True,
        labels=["2026-02", "2026-03"],
        values=[500.0, 600.0],
        sql="",
    )
    found = _codes(_build(charts=[months], tests=[]))
    assert found["sales_up"].params["percent"] == 20
    assert "sales_down" not in found
    assert "data_to_check" not in found


def test_nothing_to_say_without_the_data() -> None:
    assert recommendations(_build(charts=[], tests=[])) == []


@pytest.mark.parametrize("locale", list(Locale))
def test_the_report_is_one_page_with_the_business_name(locale: Locale) -> None:
    def t(key: str, **params: object) -> str:
        return get_translator().t(key, locale, **params)

    html = build_brief(
        _build(), business="Abarrotería <El Sol>", t=t, currency="B/.", timezone="America/Panama"
    )
    assert html.startswith("<!DOCTYPE html>")
    # Names from files and from the user are text, never HTML.
    assert "Abarrotería &lt;El Sol&gt;" in html
    assert "<b>5 lb</b>" not in html
    assert "B/. 2,092.20" in html
    assert t("brief.todo") in html
    assert t("brief.restock_now", products="Azúcar, Jabón") in html
    # One file, nothing loaded from the internet, so it opens anywhere and prints well.
    assert "http://" not in html and "https://" not in html
    assert "<script" not in html
    # Even if a name slipped through unescaped, the page itself forbids running code.
    assert "default-src 'none'" in html


def test_an_unfinished_month_is_judged_by_its_pace() -> None:
    """March has data up to day 10: 300 in 10 days beats February's 784 in 28."""
    months = ChartData(
        id="sales_by_month",
        kind="line",
        money=True,
        labels=["2026-02", "2026-03"],
        values=[784.0, 300.0],
        sql="",
        last_day=dt.date(2026, 3, 10),
    )
    found = _codes(_build(charts=[months], tests=[]))
    assert "sales_down" not in found
    assert "sales_down_pace" not in found
    months = months.model_copy(update={"values": [784.0, 150.0]})
    found = _codes(_build(charts=[months], tests=[]))
    assert found["sales_down_pace"].params["day"] == 10
