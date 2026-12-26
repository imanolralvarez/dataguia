"""The numbers as an Excel workbook, ready to take to the accountant or a meeting.

It only arranges what the model already calculated: no number is computed here.
"""

import datetime as dt
import io
from collections.abc import Callable, Iterable, Sequence

from openpyxl import Workbook
from openpyxl.cell import Cell
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from dataguia.modeling.gold_models import ControlCheck, GoldBuildInfo
from dataguia.regional import local_time

Translate = Callable[..., str]

BRAND = "0B6E79"
LIGHT = "F3F6F8"
MUTED = "5B6B7A"
MONEY_METRICS = frozenset(
    {"net_sales", "returns", "tips", "average_ticket", "gross_margin", "expenses"}
)
MISSING = "—"
# Excel limits sheet names to 31 characters, without some symbols.
_SHEET_FORBIDDEN = str.maketrans({c: " " for c in "[]:*?/\\"})
MAX_SHEET_NAME = 31
# Text that starts with one of these is run as a formula by Excel.
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
WIDTHS = {"narrow": 14, "normal": 24, "wide": 48, "sql": 90}


def _money_format(currency: str) -> str:
    return f'"{currency} "#,##0.00;"{currency} "-#,##0.00'


def _sheet_name(name: str) -> str:
    return name.translate(_SHEET_FORBIDDEN).strip()[:MAX_SHEET_NAME]


def _write(sheet: Worksheet, row: int, column: int, value: object) -> Cell:
    """Write a value. Text is always text, even if it looks like a formula."""
    cell: Cell = sheet.cell(row=row, column=column)
    if isinstance(value, str):
        cell.value = value
        if value.startswith(_FORMULA_START):
            # Stored as plain text: a product called "=HYPERLINK(...)" must not run.
            cell.data_type = "s"
    else:
        cell.value = value
    return cell


def _header(sheet: Worksheet, row: int, titles: Sequence[str]) -> None:
    for column, title in enumerate(titles, start=1):
        cell = _write(sheet, row, column, title)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=BRAND)
        cell.alignment = Alignment(vertical="center")
    sheet.freeze_panes = sheet.cell(row=row + 1, column=1)


def _widths(sheet: Worksheet, widths: Iterable[str]) -> None:
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = WIDTHS[width]


def _rows(sheet: Worksheet, start: int, rows: Iterable[Sequence[object]]) -> int:
    row = start
    for values in rows:
        for column, value in enumerate(values, start=1):
            _write(sheet, row, column, value)
        row += 1
    return row


class _Report:
    def __init__(
        self, build: GoldBuildInfo, company: str, t: Translate, currency: str, timezone: str
    ) -> None:
        self.build = build
        self.company = company
        self.t = t
        self.money = _money_format(currency)
        self.timezone = timezone
        self.book = Workbook()

    def summary(self, control: ControlCheck | None) -> None:
        sheet = self.book.active
        if sheet is None:  # a new workbook always has one sheet
            sheet = self.book.create_sheet()
        sheet.title = _sheet_name(self.t("report.summary"))
        title = _write(sheet, 1, 1, self.t("report.title", company=self.company))
        title.font = Font(bold=True, size=16, color=BRAND)
        made = local_time(self.build.built_at, self.timezone)
        when = self.t("report.made", day=made.strftime("%d/%m/%Y"), time=made.strftime("%H:%M"))
        if self.build.stock_date:
            stock_day = self.build.stock_date.strftime("%d/%m/%Y")
            when += " · " + self.t("numbers.stock_day", day=stock_day)
        _write(sheet, 2, 1, when).font = Font(color=MUTED)
        _header(
            sheet, 4, [self.t("report.indicator"), self.t("report.value"), self.t("report.meaning")]
        )
        row = 5
        for metric in self.build.metrics:
            _write(sheet, row, 1, self.t(f"metrics.{metric.id}.name")).font = Font(bold=True)
            value = _write(sheet, row, 2, MISSING if metric.value is None else metric.value)
            if metric.value is not None:
                value.number_format = self.money if metric.id in MONEY_METRICS else "#,##0"
            _write(sheet, row, 3, self.t(f"metrics.{metric.id}.help"))
            row += 1
        if control and control.control is not None:
            # The numbers instead of a sentence: the accountant can check the subtraction.
            year, month = control.month.split("-")
            when = f"{self.t(f'months.{month}')} {year}"
            for name, amount in (
                ("reported", control.report),
                ("control", control.control),
                ("difference", control.difference),
            ):
                label = self.t(f"report.{name}", month=when)
                _write(sheet, row, 1, label).font = Font(bold=True)
                _write(sheet, row, 2, amount).number_format = self.money
                _write(sheet, row, 3, self.t(f"report.{name}_help"))
                row += 1
        passed = sum(result.passed for result in self.build.tests)
        note = self.t("model.tests_summary", passed=passed, total=len(self.build.tests))
        _write(sheet, row + 1, 1, note).font = Font(italic=True, color=MUTED)
        _write(sheet, row + 2, 1, self.t("report.footer")).font = Font(italic=True, color=MUTED)
        _widths(sheet, ["normal", "narrow", "wide"])

    def charts(self) -> None:
        for data in self.build.charts:
            title = self.t(f"charts.{data.id}.title")
            sheet = self.book.create_sheet(_sheet_name(title))
            _header(sheet, 1, [self.t("report.label"), self.t("report.value")])
            end = _rows(sheet, 2, zip(data.labels, data.values, strict=True))
            for row in range(2, end):
                sheet.cell(row=row, column=2).number_format = self.money if data.money else "#,##0"
            _widths(sheet, ["wide", "narrow"])
            chart: LineChart | BarChart
            if data.kind == "line":
                chart = LineChart()
            else:
                chart = BarChart()
                chart.type = "bar"
                # Largest first, as on the screen.
                chart.y_axis.scaling.orientation = "minMax"
                chart.x_axis.scaling.orientation = "maxMin"
            chart.title = title
            chart.legend = None
            chart.height, chart.width = 9, 18
            values = Reference(sheet, min_col=2, min_row=1, max_row=end - 1)
            chart.add_data(values, titles_from_data=True)
            chart.set_categories(Reference(sheet, min_col=1, min_row=2, max_row=end - 1))
            chart.series[0].graphicalProperties.line.solidFill = BRAND
            chart.series[0].graphicalProperties.solidFill = BRAND
            sheet.add_chart(chart, "D2")

    def orders(self) -> None:
        """The order to place, second in the book: ready to send to the supplier."""
        if not self.build.orders:
            return
        sheet = self.book.create_sheet(_sheet_name(self.t("brief.orders")), 1)
        keys = ("product", "units", "cost", "stock", "days_left", "class")
        _header(sheet, 1, [self.t(f"orders.{key}") for key in keys])
        rows = [
            (o.product, o.units, MISSING if o.cost is None else o.cost, o.stock, o.days_left, o.abc)
            for o in self.build.orders
        ]
        end = _rows(sheet, 2, rows)
        for row in range(2, end):
            sheet.cell(row=row, column=3).number_format = self.money
        _write(sheet, end + 1, 1, self.t("orders.how")).font = Font(italic=True, color=MUTED)
        _widths(sheet, ["wide", "narrow", "narrow", "narrow", "narrow", "narrow"])

    def quality(self) -> None:
        sheet = self.book.create_sheet(_sheet_name(self.t("report.quality")))
        _header(sheet, 1, [self.t("report.test"), self.t("report.table"), self.t("report.result")])
        rows = []
        for result in self.build.tests:
            name = self.t(f"quality_names.{result.code}")
            table = self.t(f"gold_tables.{result.table}")
            if result.passed:
                outcome = self.t("report.passed")
            else:
                outcome = self.t("report.failed" if result.blocking else "report.warning")
            rows.append((name, table, outcome))
        _rows(sheet, 2, rows)
        _widths(sheet, ["wide", "normal", "narrow"])

    def dictionary(self) -> None:
        sheet = self.book.create_sheet(_sheet_name(self.t("report.dictionary")))
        _header(
            sheet,
            1,
            [
                self.t("report.table"),
                self.t("columns.name"),
                self.t("model.meaning"),
                self.t("columns.type"),
                self.t("model.source"),
            ],
        )
        rows = [
            (
                entry.table,
                entry.column,
                self.t(f"dictionary.{entry.column}"),
                entry.type,
                ", ".join(f"{s.file} → {s.original or s.column}" for s in entry.sources),
            )
            for entry in self.build.dictionary
        ]
        _rows(sheet, 2, rows)
        _widths(sheet, ["normal", "normal", "wide", "narrow", "wide"])

    def formulas(self) -> None:
        sheet = self.book.create_sheet(_sheet_name(self.t("report.formulas")))
        _header(sheet, 1, [self.t("report.indicator"), "SQL"])
        rows = [(self.t(f"metrics.{m.id}.name"), m.sql) for m in self.build.metrics]
        rows += [(self.t(f"charts.{c.id}.title"), c.sql) for c in self.build.charts]
        _rows(sheet, 2, rows)
        _widths(sheet, ["normal", "sql"])

    def save(self) -> bytes:
        out = io.BytesIO()
        self.book.save(out)
        return out.getvalue()


def build_report(
    build: GoldBuildInfo,
    *,
    company: str,
    t: Translate,
    currency: str,
    timezone: str,
    control: ControlCheck | None = None,
) -> bytes:
    """The workbook: summary, one sheet per chart, quality, dictionary and formulas."""
    report = _Report(build, company, t, currency, timezone)
    report.summary(control)
    report.charts()
    report.orders()
    report.quality()
    report.dictionary()
    report.formulas()
    return report.save()


def made_today(timezone: str) -> dt.date:
    """The business's day, for the file name."""
    return local_time(dt.datetime.now(dt.UTC), timezone).date()
