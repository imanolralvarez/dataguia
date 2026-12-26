"""The monthly report for the client: one page with the numbers and what to do.

Recommendations come from fixed rules over numbers the model already calculated: no
AI, so the same data always gives the same advice. The page is a single HTML file
with no scripts and nothing loaded from the internet: it opens on any phone and prints
to PDF from the browser.
"""

import datetime as dt
from collections.abc import Callable
from html import escape

from pydantic import BaseModel

from dataguia.analytics.forecast import forecast
from dataguia.bi.compare import month_change, month_rows
from dataguia.modeling.charts import ChartData
from dataguia.modeling.gold_models import ControlCheck, GoldBuildInfo
from dataguia.regional import local_time
from dataguia.storage.profile import BRAND_COLORS, brand_color

Translate = Callable[..., str]

# A change smaller than this is noise, not news.
SALES_CHANGE = 0.10
SOON_DAYS = 7
MAX_NAMES = 3
MONEY_METRICS = frozenset(
    {"net_sales", "returns", "tips", "average_ticket", "gross_margin", "expenses"}
)
_MONTHS = frozenset({"month", "before", "first", "last"})
BAR_CHARTS = ("top_products", "days_of_stock", "idle_stock", "sales_by_seller")
# Little words that don't make good initials: "Ferretería El Tornillo" is FT.
_SMALL_WORDS = frozenset({"de", "del", "la", "las", "el", "los", "y", "the", "of", "and"})


def initials(name: str) -> str:
    """Two letters for the badge of the report: first letters of the first two words."""
    words = name.split()
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][:2].upper()
    big = [word for word in words if word.lower() not in _SMALL_WORDS] or words
    if len(big) == 1:
        return big[0][:2].upper()
    return (big[0][0] + big[1][0]).upper()


class Recommendation(BaseModel):
    """Something to do. Its text is ``brief.<code>``."""

    code: str
    params: dict[str, str | int | float]


def _chart(build: GoldBuildInfo, chart_id: str) -> ChartData | None:
    return next((c for c in build.charts if c.id == chart_id), None)


def _names(labels: list[str]) -> str:
    return ", ".join(labels[:MAX_NAMES])


def _metric(build: GoldBuildInfo, metric_id: str) -> float | None:
    return next((m.value for m in build.metrics if m.id == metric_id), None)


def recommendations(build: GoldBuildInfo, today: dt.date | None = None) -> list[Recommendation]:
    """What to do, most urgent first. ``today`` tells whether the last month is still going on."""
    found: list[Recommendation] = []
    if days := _chart(build, "days_of_stock"):
        pairs = list(zip(days.labels, days.values, strict=True))
        out = [label for label, value in pairs if value <= 0]
        soon = [label for label, value in pairs if 0 < value <= SOON_DAYS]
        if out:
            found.append(Recommendation(code="restock_now", params={"products": _names(out)}))
        if soon and not build.orders:
            params: dict[str, str | int | float] = {"products": _names(soon), "days": SOON_DAYS}
            found.append(Recommendation(code="restock_soon", params=params))
    if build.orders:
        # The order list says it better: how much of each, and what it costs.
        costs = [line.cost for line in build.orders if line.cost is not None]
        params = {"count": len(build.orders)}
        if costs:
            params["amount"] = round(sum(costs), 2)
        code = "order_list_cost" if costs else "order_list"
        found.append(Recommendation(code=code, params=params))
    if idle := _chart(build, "idle_stock"):
        amount = round(sum(idle.values), 2)
        if amount > 0:
            params = {"amount": amount, "products": _names(idle.labels)}
            found.append(Recommendation(code="idle_money", params=params))
    change = month_change(_chart(build, "sales_by_month"), today)
    if change and abs(change.ratio) >= SALES_CHANGE:
        params = {
            "percent": round(abs(change.ratio) * 100),
            "month": change.month,
            "before": change.before,
        }
        code = "sales_down" if change.ratio < 0 else "sales_up"
        if change.until_day:
            # An unfinished month: it's the pace, not the total, that went down or up.
            code += "_pace"
            params["day"] = change.until_day
        found.append(Recommendation(code=code, params=params))
    net = _metric(build, "net_sales")
    if (top := _chart(build, "top_products")) and top.values and net:
        share = round(top.values[0] / net * 100)
        params = {"product": top.labels[0], "share": share}
        found.append(Recommendation(code="top_product", params=params))
    failed = sum(not result.passed for result in build.tests)
    if failed:
        found.append(Recommendation(code="data_to_check", params={"count": failed}))
    return found


# The page runs no code at all: even a name that slipped through unescaped stays text.
_CSP = "default-src 'none'; style-src 'unsafe-inline'"

_STYLE = """
:root { --brand: BRAND; --accent: #F2A65A; --text: #1B2733; --muted: #5B6B7A;
  --line: #E2E8EE; --soft: #F3F6F8; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--soft); color: var(--text);
  font: 15px/1.5 "Segoe UI", "Helvetica Neue", Arial, sans-serif;
  print-color-adjust: exact; -webkit-print-color-adjust: exact; }
main { max-width: 860px; margin: 24px auto; background: #fff; padding: 40px 44px;
  border-radius: 14px; border: 1px solid var(--line); }
header { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px;
  border-bottom: 3px solid var(--brand); padding-bottom: 14px; margin-bottom: 24px; }
.who { display: flex; align-items: center; gap: 14px; }
.badge { width: 52px; height: 52px; border-radius: 50%; background: var(--brand); color: #fff;
  display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 20px;
  flex: none; }
table.months { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
.months th, .months td { padding: 8px 10px; border-bottom: 1px solid var(--line);
  text-align: right; white-space: nowrap; }
.months td:first-child { white-space: normal; }
.months th:first-child, .months td:first-child { text-align: left; }
.months th { color: var(--muted); font-weight: 600; font-size: 13px; }
.match { border-left: 4px solid #2F9E44; background: #F1F8F3; border-radius: 6px;
  padding: 10px 12px; margin: 12px 0 0; }
.match.no { border-color: var(--accent); background: #FFF8F0; }
.hint { background: var(--soft); border-radius: 8px; padding: 8px 12px; margin: 0 0 20px; }
h1 { margin: 0; font-size: 28px; } h2 { font-size: 18px; margin: 28px 0 10px; color: var(--brand); }
.muted { color: var(--muted); font-size: 13px; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; }
.card { border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; }
.card b { display: block; font-size: 22px; margin-top: 2px; }
.down { color: #C92A2A; } .up { color: #2F9E44; }
.todo li { margin: 0 0 8px; padding: 10px 12px; list-style: none;
  border-left: 4px solid var(--accent); background: #FFF8F0; border-radius: 6px; }
.todo { padding: 0; margin: 0; }
.bars div { display: grid; grid-template-columns: 180px 1fr 110px; gap: 10px; align-items: center;
  margin: 4px 0; font-size: 14px; }
.bars span.track { background: var(--soft); border-radius: 4px; height: 14px; }
.bars span.fill { display: block; background: var(--brand); height: 14px; border-radius: 4px; }
.bars .value { text-align: right; font-variant-numeric: tabular-nums; }
footer { margin-top: 32px; padding-top: 12px; border-top: 1px solid var(--line); }
@page { margin: 10mm; }
@media print { body { background: #fff; font-size: 12px; line-height: 1.35; }
  main { border: 0; margin: 0; padding: 0; max-width: none; }
  header { padding-bottom: 7px; margin-bottom: 8px; }
  .badge { width: 40px; height: 40px; font-size: 16px; } h1 { font-size: 22px; }
  h2 { font-size: 14px; margin: 0 0 5px; break-after: avoid; } p { margin: 0 0 6px; }
  ul { margin: 0; padding-left: 16px; } .muted, .months, .months th, .bars div { font-size: 11px; }
  section { margin-bottom: 9px; } section, .card, tr { break-inside: avoid; }
  .long { break-inside: auto; }
  .cards { grid-template-columns: repeat(4, 1fr); gap: 6px; margin-bottom: 6px; }
  .card { padding: 5px 9px; } .card b { font-size: 16px; margin: 0; }
  .todo li { margin: 0 0 3px; padding: 3px 9px; } .match { margin: 0; padding: 5px 9px; }
  .more { columns: 2; column-gap: 8mm; } .orders th { white-space: normal; }
  .months th, .months td { padding: 2px 4px; } .orders td:first-child { width: 45%; }
  .bars div { grid-template-columns: 120px 1fr 72px; gap: 6px; margin: 1px 0; }
  .bars span.track, .bars span.fill { height: 10px; }
  footer { margin: 6px 0 0; padding-top: 5px; } .no-print { display: none; } }
@media (max-width: 600px) { main { padding: 22px; margin: 0; border-radius: 0; }
  .bars div { grid-template-columns: 110px 1fr 80px; } header { display: block; }
  .cards { grid-template-columns: 1fr 1fr; } .months th, .months td { padding: 8px 4px; }
  .orders th { white-space: normal; } }
"""


class _Brief:
    def __init__(self, build: GoldBuildInfo, t: Translate, currency: str, today: dt.date) -> None:
        self.build = build
        self.today = today
        self.t = t
        self.currency = currency

    def money(self, value: float) -> str:
        return f"{self.currency} {value:,.2f}"

    def number(self, metric_id: str, value: float | None) -> str:
        if value is None:
            return "—"
        return self.money(value) if metric_id in MONEY_METRICS else f"{value:,.0f}"

    def month(self, label: str) -> str:
        """'2026-02' as people read it: 'feb 2026'."""
        year, _, month = label.partition("-")
        try:
            return f"{self.t(f'months.{month}')} {year}"
        except KeyError:
            return label

    def text(self, key: str, **params: object) -> str:
        """A translated text, with every value escaped: names come from files."""
        safe: dict[str, str] = {}
        for name, value in params.items():
            if name == "amount" and isinstance(value, float):
                shown = self.money(value)
            elif name in _MONTHS and isinstance(value, str):
                shown = self.month(value)
            else:
                shown = str(value)
            safe[name] = escape(shown)
        return self.t(key, **safe)

    def cards(self) -> str:
        months = _chart(self.build, "sales_by_month")
        change = month_change(months, self.today)
        cells = []
        for metric in self.build.metrics:
            note = ""
            if metric.id == "net_sales" and change:
                css = "down" if change.ratio < 0 else "up"
                if change.until_day:
                    vs = self.text(
                        "brief.vs_pace",
                        last=change.month,
                        month=change.before,
                        day=change.until_day,
                    )
                else:
                    vs = self.text("brief.vs", last=change.month, month=change.before)
                note = f'<div class="{css}">{change.ratio:+.0%} {vs}</div>'
            name = escape(self.t(f"metrics.{metric.id}.name"))
            value = escape(self.number(metric.id, metric.value))
            cells.append(
                f'<div class="card"><span class="muted">{name}</span><b>{value}</b>{note}</div>'
            )
        total = ""
        if change:
            text = self.text("brief.all_months", last=change.month, month=change.before)
            total = f'<p class="muted">{text}</p>'
        return f'<div class="cards">{"".join(cells)}</div>{total}'

    def control(self, check: ControlCheck | None) -> str:
        """Whether the month says the same as the client's own register."""
        if check is None or check.control is None or check.difference is None:
            return ""
        text = self.text(
            "brief.control_ok" if check.matches else "brief.control_differs",
            month=check.month,
            control=self.money(check.control),
            report=self.money(check.report),
            difference=self.money(abs(check.difference)),
        )
        return f'<p class="match{"" if check.matches else " no"}">{text}</p>'

    def month_table(self) -> str:
        """This month against the one before, every number side by side."""
        months = _chart(self.build, "sales_by_month")
        rows = month_rows(self.build.by_month, months, self.today)
        if not rows:
            return ""
        before, last = sorted(self.build.by_month)[-2:]
        lines = []
        for row in rows:
            change = ""
            if row.change is not None:
                css = "down" if row.change < 0 else "up"
                change = f'<span class="{css}">{row.change:+.0%}</span>'
            lines.append(
                f"<tr><td>{escape(self.t(f'metrics.{row.metric}.name'))}</td>"
                f"<td>{escape(self.number(row.metric, row.before))}</td>"
                f"<td>{escape(self.number(row.metric, row.last))}</td><td>{change}</td></tr>"
            )
        head = "".join(
            f"<th>{escape(text)}</th>"
            for text in (
                self.t("brief.metric"),
                self.month(before),
                self.month(last),
                self.t("brief.change"),
            )
        )
        note = ""
        pace = month_change(months, self.today)
        if pace and pace.until_day and pace.month == last:
            text = self.text("brief.pace_note", month=last, day=pace.until_day)
            note = f'<p class="muted">{text}</p>'
        return (
            f"<section><h2>{escape(self.t('brief.month_table'))}</h2>"
            f'<table class="months"><thead><tr>{head}</tr></thead>'
            f"<tbody>{''.join(lines)}</tbody></table>{note}</section>"
        )

    def todo(self) -> str:
        items = [
            f"<li>{self.text(f'brief.{r.code}', **r.params)}</li>"
            for r in recommendations(self.build, self.today)
        ]
        if not items:
            items = [f"<li>{escape(self.t('brief.nothing'))}</li>"]
        return f'<ul class="todo">{"".join(items)}</ul>'

    def outlook(self) -> str:
        """Next month's sales and which products make the money, in two sentences."""
        lines = []
        if expected := forecast(_chart(self.build, "sales_by_month"), self.today):
            lines.append(
                self.text(
                    "brief.forecast",
                    month=expected.month,
                    low=self.money(expected.low),
                    high=self.money(expected.high),
                    error=round(expected.error * 100),
                )
            )
        if abc := self.build.abc:
            lines.append(
                self.text(
                    "brief.abc",
                    count=abc.a_products,
                    total=abc.products,
                    share=round(abc.a_share * 100),
                    products=_names(abc.a_names),
                )
            )
        if not lines:
            return ""
        items = "".join(f"<li>{line}</li>" for line in lines)
        return f"<section><h2>{escape(self.t('brief.outlook'))}</h2><ul>{items}</ul></section>"

    def orders(self) -> str:
        """The order to place, ready to send to the supplier."""
        if not self.build.orders:
            return ""
        head = "".join(
            f"<th>{escape(self.t(f'orders.{key}'))}</th>"
            for key in ("product", "units", "cost", "stock", "days_left", "class")
        )
        rows = "".join(
            f"<tr><td>{escape(line.product)}</td><td>{line.units:,}</td>"
            f"<td>{'—' if line.cost is None else escape(self.money(line.cost))}</td>"
            f"<td>{line.stock:,.0f}</td><td>{line.days_left:,.1f}</td><td>{line.abc}</td></tr>"
            for line in self.build.orders
        )
        costs = [line.cost for line in self.build.orders if line.cost is not None]
        # What the supplier will charge: the number the owner needs to have ready.
        total = ""
        if costs:
            text = self.text("orders.total", amount=round(sum(costs), 2), count=len(costs))
            total = f"<p><b>{text}</b></p>"
        return (
            f"<section class='long'><h2>{escape(self.t('brief.orders'))}</h2>"
            f"<p class='muted'>{escape(self.t('orders.how'))}</p>"
            f'<table class="months orders"><thead><tr>{head}</tr></thead>'
            f"<tbody>{rows}</tbody></table>{total}"
            "</section>"
        )

    def bars(self, chart: ChartData) -> str:
        top = max((abs(v) for v in chart.values), default=0) or 1
        rows = []
        for label, value in zip(chart.labels, chart.values, strict=True):
            width = max(0.0, value) / top * 100
            if chart.id == "days_of_stock" and value <= 0:
                shown = self.t("charts.out_of_stock")
            else:
                shown = self.money(value) if chart.money else f"{value:,.0f}"
            rows.append(
                f"<div><span>{escape(label)}</span>"
                f'<span class="track"><span class="fill" style="width:{width:.1f}%"></span></span>'
                f'<span class="value">{escape(shown)}</span></div>'
            )
        title = escape(self.t(f"charts.{chart.id}.title"))
        help_text = escape(self.t(f"charts.{chart.id}.help"))
        return (
            f"<section><h2>{title}</h2><p class='muted'>{help_text}</p>"
            f'<div class="bars">{"".join(rows)}</div></section>'
        )


def build_brief(
    build: GoldBuildInfo,
    *,
    business: str,
    t: Translate,
    currency: str,
    timezone: str,
    color: str = BRAND_COLORS[0],
    control: ControlCheck | None = None,
) -> str:
    """The whole report as one HTML page, in the client's color."""
    style = _STYLE.replace("BRAND", brand_color(color))
    brief = _Brief(build, t, currency, brief_file_day(timezone))
    made = local_time(build.built_at, timezone)
    months = _chart(build, "sales_by_month")
    period = ""
    if months and months.labels:
        period = brief.text("brief.period", first=months.labels[0], last=months.labels[-1])
    made_text = brief.text("brief.made", day=made.strftime("%d/%m/%Y"))
    charts = "".join(brief.bars(c) for c in build.charts if c.id in BAR_CHARTS)
    title = escape(t("brief.title"))
    name = escape(business)
    return f"""<!DOCTYPE html>
<html lang="{escape(t("brief.lang"))}">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{_CSP}">
<title>{title} · {name}</title><style>{style}</style></head>
<body><main>
<header><div class="who"><div class="badge" aria-hidden="true">{escape(initials(business))}</div>
<div><div class="muted">{title}</div><h1>{name}</h1></div></div>
<div class="muted">{period}<br>{made_text}</div></header>
<p class="hint muted no-print">{escape(t("brief.print_hint"))}</p>
<section><h2>{escape(t("brief.todo"))}</h2>{brief.todo()}</section>
<section><h2>{escape(t("brief.numbers"))}</h2>{brief.cards()}{brief.control(control)}</section>
{brief.outlook()}
<div class="more">
{brief.orders()}
{brief.month_table()}
{charts}
</div>
<footer class="muted">{escape(t("brief.footer"))}</footer>
</main></body></html>
"""


def brief_file_day(timezone: str) -> dt.date:
    """The business's day, for the file name."""
    return local_time(dt.datetime.now(dt.UTC), timezone).date()
