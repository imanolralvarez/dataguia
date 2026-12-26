"""The monthly report for the client: numbers, and what to do about them."""

import datetime as dt
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from dataguia.bi.brief import Recommendation, build_brief, initials, recommendations
from dataguia.bi.compare import month_rows
from dataguia.i18n import get_translator
from dataguia.modeling.charts import ChartData
from dataguia.modeling.gold_models import (
    AbcSummary,
    ControlCheck,
    GoldBuildInfo,
    MetricValue,
    OrderLine,
    QualityResult,
)
from dataguia.modeling.metrics import METRICS
from dataguia.settings import Locale
from dataguia.storage.profile import BRAND_COLORS

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
BROWSER = next(filter(None, map(shutil.which, ("google-chrome", "chromium", EDGE))), "")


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


def _t(key: str, **params: object) -> str:
    return get_translator().t(key, Locale.ES, **params)


def _brief(build: GoldBuildInfo, **options: str) -> str:
    return build_brief(
        build,
        business=options.pop("business", "Ferretería El Tornillo"),
        t=_t,
        currency="B/.",
        timezone="America/Panama",
        **options,
    )


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Ferretería El Tornillo", "FT"),
        ("Abarrotería", "AB"),
        ("ángel de la guarda", "ÁG"),
        ("  ", "?"),
        ("123 Ventas", "1V"),
    ],
)
def test_initials_of_the_business(name: str, expected: str) -> None:
    assert initials(name) == expected


def test_the_report_carries_the_brand_of_the_client() -> None:
    html = _brief(_build(), color=BRAND_COLORS[2])
    assert f"--brand: {BRAND_COLORS[2]}" in html
    assert ">FT<" in html
    # Only CSS: no pictures from outside, no code.
    assert "<img" not in html and "<script" not in html


def test_a_color_outside_the_list_is_refused() -> None:
    with pytest.raises(ValueError, match="color"):
        _brief(_build(), color="red; background: url(x)")


def _by_month() -> dict[str, dict[str, float | None]]:
    return {
        "2026-02": {"net_sales": 740.0, "invoices": 50, "units": 120, "average_ticket": 14.8},
        "2026-03": {"net_sales": 552.2, "invoices": 40, "units": 100, "average_ticket": 13.81},
    }


def test_this_month_against_the_one_before() -> None:
    html = _brief(_build(by_month=_by_month()))
    assert _t("brief.month_table") in html
    assert "B/. 740.00" in html and "B/. 552.20" in html
    # Net sales fell 25 %, and the ticket 7 %.
    assert "-25%" in html and "-7%" in html
    # The card adds up the whole period, so the page says what the percentage compares.
    assert html.count("El porcentaje compara solo") == 1


def test_what_to_do_comes_before_the_numbers() -> None:
    html = _brief(_build())
    assert html.index(_t("brief.todo")) < html.index(_t("brief.numbers"))


def test_the_print_hint_is_not_printed() -> None:
    html = _brief(_build())
    assert _t("brief.print_hint") in html
    assert ".no-print" in html and "@page" in html


def _full_month(*, stock: bool) -> str:
    """The fullest month a shop can have, with its inventory file or without it."""
    names = [f"Aceite de girasol {n} L" for n in range(1, 31)]
    falling = [900.0 - 80 * n for n in range(10)]
    metrics = [m.id for m in METRICS if stock or m.id not in ("gross_margin", "stock_units")]
    charts = [
        _chart("sales_by_month", ["2026-08", "2026-09", "2026-10", "2026-11"], [41, 45, 46, 40]),
        _chart("top_products", names[:10], falling),
        _chart("sales_by_seller", names[:10], falling),
        _chart("days_of_stock", names[:10], list(range(10)), money=False),
        _chart("idle_stock", names[:10], falling),
    ]
    line = OrderLine(product="", abc="A", stock=2, sold=60, days_left=1, units=26, cost=1260.5)
    return _brief(
        _build(
            charts=charts if stock else charts[:3],
            metrics=[MetricValue(id=m, value=21350.75, sql="", columns=[]) for m in metrics],
            by_month={month: dict.fromkeys(metrics, 4100.5) for month in ("2026-10", "2026-11")},
            orders=[line.model_copy(update={"product": name}) for name in names if stock],
            abc=AbcSummary(products=40, a_products=10, a_share=0.8, a_names=names[:10]),
        ),
        control=ControlCheck(month="2026-11", report=4100.0, control=4100.0),
    )


@pytest.mark.skipif(not BROWSER, reason="needs Edge or Chrome to print")
@pytest.mark.parametrize(("stock", "sides"), [(False, 1), (True, 2)])
def test_the_fullest_month_prints_on_one_sheet(tmp_path: Path, stock: bool, sides: int) -> None:
    """It's sold as one sheet: with inventory and thirty products to order, on both sides."""
    page, pdf = tmp_path / "informe.html", tmp_path / "informe.pdf"
    page.write_text(_full_month(stock=stock), encoding="utf-8")
    options = ("--headless=new", "--disable-gpu", f"--user-data-dir={tmp_path / 'browser'}")
    command = [BROWSER, *options, f"--print-to-pdf={pdf}", page.as_uri()]
    subprocess.run(command, check=True, capture_output=True, timeout=60)
    printed = len(re.findall(rb"/Type\s*/Page\b", pdf.read_bytes()))
    assert printed == sides


def test_the_bars_are_printed_without_asking_for_background_graphics() -> None:
    """Browsers leave backgrounds out of the paper, and each bar is one."""
    body = re.search(r"\nbody \{(.*?)\}", _brief(_build()), re.DOTALL)
    assert body and "print-color-adjust: exact" in body[1]


def test_an_unfinished_month_compares_totals_by_pace() -> None:
    """March up to day 10: 300 in 10 days against 784 in 28 days is a rise in pace."""
    months = ChartData(
        id="sales_by_month",
        kind="line",
        money=True,
        labels=["2026-02", "2026-03"],
        values=[784.0, 300.0],
        sql="",
        last_day=dt.date(2026, 3, 10),
    )
    rows = month_rows(
        {"2026-02": {"net_sales": 784.0}, "2026-03": {"net_sales": 300.0}},
        months,
        today=dt.date(2026, 3, 10),
    )
    (row,) = rows
    assert row.metric == "net_sales"
    assert row.change == pytest.approx((300 / 10) / (784 / 28) - 1)


def _orders() -> list[OrderLine]:
    return [
        OrderLine(
            product="Arroz <5 lb>", abc="A", stock=2, sold=60, days_left=1, units=26, cost=26
        ),
        OrderLine(product="Sal", abc="C", stock=1, sold=6, days_left=5, units=2),
    ]


def test_an_order_list_replaces_restock_soon_and_says_what_it_costs() -> None:
    found = _codes(_build(orders=_orders()))
    assert "restock_soon" not in found
    assert "restock_now" in found  # what already ran out is still said first
    assert found["order_list_cost"].params == {"count": 2, "amount": 26}
    found = _codes(_build(orders=[_orders()[1]]))
    assert found["order_list"].params == {"count": 1}


def test_the_report_says_what_to_order_and_what_to_expect() -> None:
    abc = AbcSummary(products=8, a_products=2, a_share=0.8, a_names=["Arroz", "Aceite"])
    months = _chart(
        "sales_by_month", ["2026-01", "2026-02", "2026-03", "2026-04"], [100, 110, 90, 120]
    )
    months = months.model_copy(update={"kind": "line", "last_day": dt.date(2026, 4, 30)})
    page = _brief(_build(charts=[months], orders=_orders(), abc=abc))
    assert _t("brief.orders") in page
    assert "Arroz &lt;5 lb&gt;" in page and "<5 lb>" not in page
    assert "B/. 26.00" in page
    # The total the supplier will charge, counting only the products that have a cost.
    assert "El pedido cuesta unos B/. 26.00 (1 producto con costo)." in page
    assert "may 2026" in page and "B/. 88.89" in page and "B/. 124.44" in page
    assert "2 de tus 8 productos hacen el 80 %" in page
    headings = [f"<h2>{_t(f'brief.{key}')}</h2>" for key in ("todo", "outlook", "orders")]
    assert [page.index(h) for h in headings] == sorted(page.index(h) for h in headings)


def test_no_orders_no_order_section() -> None:
    assert _t("brief.orders") not in _brief(_build())


@pytest.mark.parametrize("locale", list(Locale))
@pytest.mark.parametrize(
    ("control", "key"), [(552.2, "brief.control_ok"), (600.0, "brief.control_differs")]
)
def test_the_report_says_whether_it_matches_the_register(
    locale: Locale, control: float, key: str
) -> None:
    def t(key: str, **params: object) -> str:
        return get_translator().t(key, locale, **params)

    check = ControlCheck(month="2026-03", report=552.2, control=control)
    options = {"business": "Tienda", "t": t, "currency": "B/.", "timezone": "America/Panama"}
    html = build_brief(_build(), control=check, **options)  # type: ignore[arg-type]
    month = t("months.03") + " 2026"
    amounts = {"control": f"B/. {control:,.2f}", "report": "B/. 552.20"}
    difference = "B/. 47.80"
    assert t(key, month=month, difference=difference, **amounts) in html
    # Nothing to say until someone compares it.
    empty = check.model_copy(update={"control": None})
    for nothing in (None, empty):
        page = build_brief(_build(), control=nothing, **options)  # type: ignore[arg-type]
        assert 'class="match' not in page
