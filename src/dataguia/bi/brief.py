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

from dataguia.bi.compare import month_change
from dataguia.modeling.charts import ChartData
from dataguia.modeling.gold_models import GoldBuildInfo
from dataguia.regional import local_time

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
        if soon:
            params: dict[str, str | int | float] = {"products": _names(soon), "days": SOON_DAYS}
            found.append(Recommendation(code="restock_soon", params=params))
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
:root { --brand: #0B6E79; --accent: #F2A65A; --text: #1B2733; --muted: #5B6B7A;
  --line: #E2E8EE; --soft: #F3F6F8; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--soft); color: var(--text);
  font: 15px/1.5 "Segoe UI", "Helvetica Neue", Arial, sans-serif; }
main { max-width: 860px; margin: 24px auto; background: #fff; padding: 40px 44px;
  border-radius: 14px; border: 1px solid var(--line); }
header { display: flex; justify-content: space-between; align-items: flex-end;
  border-bottom: 3px solid var(--brand); padding-bottom: 14px; margin-bottom: 24px; }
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
@media print { body { background: #fff; } main { border: 0; margin: 0; padding: 0; }
  h2 { break-after: avoid; } section { break-inside: avoid; } }
@media (max-width: 600px) { main { padding: 22px; margin: 0; border-radius: 0; }
  .bars div { grid-template-columns: 110px 1fr 80px; } header { display: block; } }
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
        cells = []
        for metric in self.build.metrics:
            note = ""
            change = month_change(months, self.today)
            if metric.id == "net_sales" and change:
                css = "down" if change.ratio < 0 else "up"
                if change.until_day:
                    vs = self.text("brief.vs_pace", month=change.before, day=change.until_day)
                else:
                    vs = self.text("brief.vs", month=change.before)
                note = f'<div class="{css}">{change.ratio:+.0%} {vs}</div>'
            name = escape(self.t(f"metrics.{metric.id}.name"))
            value = escape(self.number(metric.id, metric.value))
            cells.append(
                f'<div class="card"><span class="muted">{name}</span><b>{value}</b>{note}</div>'
            )
        return f'<div class="cards">{"".join(cells)}</div>'

    def todo(self) -> str:
        items = [
            f"<li>{self.text(f'brief.{r.code}', **r.params)}</li>"
            for r in recommendations(self.build, self.today)
        ]
        if not items:
            items = [f"<li>{escape(self.t('brief.nothing'))}</li>"]
        return f'<ul class="todo">{"".join(items)}</ul>'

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
    build: GoldBuildInfo, *, business: str, t: Translate, currency: str, timezone: str
) -> str:
    """The whole report as one HTML page."""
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
<title>{title} · {name}</title><style>{_STYLE}</style></head>
<body><main>
<header><div><div class="muted">{title}</div><h1>{name}</h1></div>
<div class="muted">{period}<br>{made_text}</div></header>
<section><h2>{escape(t("brief.numbers"))}</h2>{brief.cards()}</section>
<section><h2>{escape(t("brief.todo"))}</h2>{brief.todo()}</section>
{charts}
<footer class="muted">{escape(t("brief.footer"))}</footer>
</main></body></html>
"""


def brief_file_day(timezone: str) -> dt.date:
    """The business's day, for the file name."""
    return local_time(dt.datetime.now(dt.UTC), timezone).date()
