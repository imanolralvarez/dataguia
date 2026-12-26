"""The Excel report: what a business owner takes to the accountant or a meeting."""

import datetime as dt
import io

import pytest
from openpyxl import load_workbook
from openpyxl.workbook.workbook import Workbook

from dataguia.bi.report import build_report
from dataguia.i18n import get_translator
from dataguia.modeling.charts import ChartData
from dataguia.modeling.gold_models import (
    ControlCheck,
    DictionaryEntry,
    GoldBuildInfo,
    MetricValue,
    OrderLine,
    QualityResult,
    Source,
)
from dataguia.settings import Locale

TRICK = '=HYPERLINK("http://evil.example","clic")'


def _build() -> GoldBuildInfo:
    return GoldBuildInfo(
        built_at=dt.datetime(2026, 11, 29, 4, 30, tzinfo=dt.UTC),
        published=True,
        stock_date=dt.date(2026, 11, 28),
        tables={"fact_sales": 3, "dim_product": 2},
        tests=[
            QualityResult(
                code="not_null",
                table="fact_sales",
                column="total",
                blocking=True,
                passed=True,
                failed_rows=0,
            ),
            QualityResult(
                code="date_range",
                table="fact_sales",
                column="date",
                blocking=False,
                passed=False,
                failed_rows=1,
            ),
        ],
        metrics=[
            MetricValue(id="net_sales", value=2092.2, sql="SELECT 1", columns=[]),
            MetricValue(id="units", value=786, sql="SELECT 2", columns=[]),
            MetricValue(id="gross_margin", value=None, sql="SELECT 3", columns=[]),
        ],
        dictionary=[
            DictionaryEntry(
                table="fact_sales",
                column="total",
                type="DECIMAL(18,4)",
                sources=[
                    Source(file="ventas.xlsx", table="ventas", column="total", original="Total")
                ],
            )
        ],
        charts=[
            ChartData(
                id="sales_by_month",
                kind="line",
                money=True,
                labels=["2026-01", "2026-02"],
                values=[800.0, 740.5],
                sql="SELECT 4",
            ),
            ChartData(
                id="top_products",
                kind="bar",
                money=True,
                labels=["Arroz", TRICK],
                values=[507.0, 10.0],
                sql="SELECT 5",
            ),
        ],
    )


def _open(locale: Locale = Locale.ES, control: ControlCheck | None = None) -> Workbook:
    def t(key: str, **params: object) -> str:
        return get_translator().t(key, locale, **params)

    content = build_report(
        _build(),
        company="mi-empresa",
        t=t,
        currency="B/.",
        timezone="America/Panama",
        control=control,
    )
    return load_workbook(io.BytesIO(content))


def _t(key: str, locale: Locale = Locale.ES, **params: object) -> str:
    return get_translator().t(key, locale, **params)


@pytest.mark.parametrize("locale", list(Locale))
def test_one_sheet_per_part_in_the_language_of_the_person(locale: Locale) -> None:
    book = _open(locale)
    assert book.sheetnames == [
        _t("report.summary", locale),
        _t("charts.sales_by_month.title", locale)[:31],
        _t("charts.top_products.title", locale)[:31],
        _t("report.quality", locale),
        _t("report.dictionary", locale),
        _t("report.formulas", locale),
    ]


def test_the_summary_has_every_number_with_its_format() -> None:
    sheet = _open().worksheets[0]
    rows = {row[0].value: row[1] for row in sheet.iter_rows() if row[0].value}
    net = rows[_t("metrics.net_sales.name")]
    assert net.value == pytest.approx(2092.2)
    assert "B/." in net.number_format
    assert rows[_t("metrics.units.name")].value == 786
    # A number that couldn't be calculated says so, instead of showing a zero.
    assert rows[_t("metrics.gross_margin.name")].value == "—"
    texts = " ".join(str(c.value) for row in sheet.iter_rows() for c in row if c.value)
    assert "mi-empresa" in texts
    # 04:30 UTC is 23:30 of the day before in Panama.
    assert _t("report.made", day="28/11/2026", time="23:30") in texts


def test_charts_are_real_excel_charts_with_their_data() -> None:
    book = _open()
    months = book[_t("charts.sales_by_month.title")[:31]]
    assert [(r[0].value, r[1].value) for r in months.iter_rows(min_row=2)] == [
        ("2026-01", 800.0),
        ("2026-02", 740.5),
    ]
    assert len(months._charts) == 1


def test_text_from_files_never_becomes_a_formula() -> None:
    """A product called '=HYPERLINK(...)' would run in Excel: it stays as text."""
    products = _open()[_t("charts.top_products.title")[:31]]
    cell = next(r[0] for r in products.iter_rows(min_row=2) if "HYPERLINK" in str(r[0].value))
    assert cell.data_type == "s"


def test_quality_dictionary_and_formulas() -> None:
    book = _open()
    quality = book[_t("report.quality")]
    results = [r[2].value for r in quality.iter_rows(min_row=2)]
    assert results.count(_t("report.passed")) == 1
    assert results.count(_t("report.warning")) == 1
    dictionary = book[_t("report.dictionary")]
    assert [c.value for c in next(dictionary.iter_rows(min_row=2))][:2] == ["fact_sales", "total"]
    formulas = book[_t("report.formulas")]
    assert "SELECT 1" in [r[1].value for r in formulas.iter_rows(min_row=2)]


def test_the_order_comes_second_ready_for_the_supplier() -> None:
    orders = [
        OrderLine(product=TRICK, abc="A", stock=2, sold=60, days_left=1, units=26, cost=26),
        OrderLine(product="Sal", abc="C", stock=1, sold=6, days_left=5, units=2),
    ]
    build = _build().model_copy(update={"orders": orders})
    content = build_report(build, company="x", t=_t, currency="B/.", timezone="America/Panama")
    book = load_workbook(io.BytesIO(content))
    assert book.sheetnames[1] == _t("brief.orders")
    sheet = book.worksheets[1]
    assert [c.value for c in sheet[2]] == [TRICK, 26, 26, 2, 1, "A"]
    assert sheet.cell(row=2, column=1).data_type == "s"  # a name never runs as a formula
    assert sheet.cell(row=2, column=3).number_format.startswith('"B/. "')
    assert sheet.cell(row=3, column=3).value == "—"


def test_the_accountant_sees_the_register_and_the_difference() -> None:
    check = ControlCheck(month="2026-02", report=740.5, control=745)
    rows = {r[0].value: r[1] for r in _open(control=check).worksheets[0].iter_rows()}
    register = rows[_t("report.control", month="feb 2026")]
    assert (register.value, "B/." in register.number_format) == (745, True)
    # Both numbers are there, so the subtraction can be checked by hand.
    assert rows[_t("report.reported", month="feb 2026")].value == 740.5
    assert rows[_t("report.difference", month="feb 2026")].value == -4.5
    # Nobody compared it: there is nothing to say.
    check = check.model_copy(update={"control": None})
    names = {r[0].value for r in _open(control=check).worksheets[0].iter_rows()}
    assert _t("report.control", month="feb 2026") not in names
