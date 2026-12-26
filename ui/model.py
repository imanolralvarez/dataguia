"""Step 3: the numbers, the quality tests and where everything comes from."""

import streamlit as st

from charts import draw_charts, money
from control import draw_control
from data import report_profile
from dataguia.api.client import ApiClient, ApiError
from dataguia.bi.brief import brief_file_day, build_brief
from dataguia.bi.compare import month_change as compare_months
from dataguia.bi.report import build_report, made_today
from dataguia.modeling.decisions import SilverSummary
from dataguia.modeling.gold_models import (
    ControlCheck,
    GoldBuildInfo,
    ModelStatus,
    MonthOverlap,
    MonthRequest,
    QualityResult,
)
from dataguia.modeling.review_models import ApplyResult
from dataguia.regional import local_day, local_time
from dataguia.settings import get_settings
from orders import draw_orders
from relations import draw_relation
from review import APPLIED
from steps import draw_empty, draw_header, link_to
from texts import error_text, month_name, plain, t, table_name

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MONEY = frozenset({"net_sales", "returns", "average_ticket", "gross_margin", "expenses"})


def _draw_problems(status: ModelStatus) -> None:
    for problem in status.problems:
        text = t(
            f"model_problems.{problem.code}",
            table=table_name(problem.table),
            column=plain(problem.column),
        )
        (st.error if problem.blocking else st.warning)(text)


def metric_text(metric_id: str, value: float | None) -> str:
    """A metric as people read it."""
    if value is None:
        return "—"
    return money(value) if metric_id in MONEY else f"{value:,.0f}"


def month_change(build: GoldBuildInfo) -> tuple[str, str, str] | None:
    """Net sales of the last month against the one before: '+12 %', 'mar 2026 vs feb 2026'
    and the sentence that says the card itself adds up every month.

    An unfinished month is compared by its daily pace, and the text says so.
    """
    months = next((c for c in build.charts if c.id == "sales_by_month"), None)
    change = compare_months(months, local_day(timezone=get_settings().validation.timezone))
    if change is None:
        return None
    last, before = month_name(change.month), month_name(change.before)
    if change.until_day:
        label = t("numbers.vs_month_pace", last=last, month=before, day=change.until_day)
    else:
        label = t("numbers.vs_month", last=last, month=before)
    note = t("numbers.all_months", last=last, month=before)
    return f"{change.ratio:+.0%}", label, note


def _draw_metrics(build: GoldBuildInfo) -> None:
    """One card per number, all the same size. Net sales says how the last month went."""
    change = month_change(build)
    if build.metrics:
        # One row: style.css splits it into as many lines as the screen needs.
        for column, metric in zip(st.columns(len(build.metrics)), build.metrics, strict=True):
            help_text = t(f"metrics.{metric.id}.help")
            if metric.coverage is not None:
                help_text += " " + t("model.coverage", percent=f"{metric.coverage:.0%}")
            delta, versus = change[:2] if metric.id == "net_sales" and change else (None, None)
            column.metric(
                t(f"metrics.{metric.id}.name"),
                metric_text(metric.id, metric.value),
                delta=delta,
                delta_description=versus,
                help=help_text,
                border=True,
                # Cards of one row keep the same height, with or without a comparison.
                height="stretch",
            )
            if metric.coverage is not None:
                column.caption(t("model.coverage", percent=f"{metric.coverage:.0%}"))
        if change:
            st.caption(change[2])


def _draw_formulas(build: GoldBuildInfo) -> None:
    st.caption(t("numbers.formulas_help"))
    for metric in build.metrics:
        st.write(f"**{t(f'metrics.{metric.id}.name')}**: {t(f'metrics.{metric.id}.help')}")
        st.code(metric.sql, language="sql")
    for chart in build.charts:
        st.write(f"**{t(f'charts.{chart.id}.title')}**: {t(f'charts.{chart.id}.help')}")
        st.code(chart.sql, language="sql")


def excel_report(company: str, build: GoldBuildInfo, control: ControlCheck | None) -> bytes:
    """The Excel report, made only when the person asks for it."""
    settings = get_settings()
    return build_report(
        build,
        company=company,
        t=t,
        currency=settings.currency_symbol,
        timezone=settings.validation.timezone,
        control=control,
    )


def _draw_context(build: GoldBuildInfo) -> None:
    """When the numbers were made, in the business's hour."""
    zone = get_settings().validation.timezone
    built = local_time(build.built_at, zone)
    text = t("numbers.updated", day=built.strftime("%d/%m/%Y"), time=built.strftime("%H:%M"))
    if build.stock_date:
        text += " · " + t("numbers.stock_day", day=build.stock_date.strftime("%d/%m/%Y"))
    st.caption(text)


def _test_text(result: QualityResult) -> str:
    return t(
        f"quality_tests.{result.code}",
        table=t(f"gold_tables.{result.table}"),
        column=t(f"dictionary.{result.column}") if result.column else "",
        rows=result.failed_rows,
    )


def _draw_tests(build: GoldBuildInfo) -> None:
    failed = [result for result in build.tests if not result.passed]
    st.write(
        t("model.tests_summary", passed=len(build.tests) - len(failed), total=len(build.tests))
    )
    for result in failed:
        show = st.error if result.blocking else st.warning
        show(_test_text(result))
    with st.expander(t("model.all_tests")):
        for result in build.tests:
            icon = "✅" if result.passed else ("⛔" if result.blocking else "⚠️")
            name = t(
                "model.test_line",
                test=t(f"quality_names.{result.code}"),
                table=t(f"gold_tables.{result.table}"),
                column=t(f"dictionary.{result.column}") if result.column else "",
            )
            st.write(f"{icon} {name}")


def _draw_dictionary(build: GoldBuildInfo) -> None:
    st.caption(t("numbers.dictionary_help"))
    for table, rows in build.tables.items():
        st.write(f"**{t(f'gold_tables.{table}')}** (`{table}`, {rows})")
        entries = [entry for entry in build.dictionary if entry.table == table]
        st.dataframe(
            {
                t("columns.name"): [e.column for e in entries],
                t("model.meaning"): [t(f"dictionary.{e.column}") for e in entries],
                t("columns.type"): [e.type for e in entries],
                t("model.source"): [
                    ", ".join(f"{s.file} → {s.original or s.column}" for s in e.sources)
                    for e in entries
                ],
            },
            hide_index=True,
        )


def _draw_summary(summary: SilverSummary) -> None:
    """Before and after of a clean table."""
    st.write(f"**{table_name(summary.table_name)}**")
    quality, rows, changed, emptied = st.columns(4)
    before, after = summary.score_before.total, summary.score_after.total
    quality.metric(t("silver.score"), f"{after} / 100", delta=after - before)
    rows.metric(
        t("silver.rows"), summary.rows_after, delta=summary.rows_after - summary.rows_before or None
    )
    changed.metric(t("silver.changed"), summary.changed_rows)
    emptied.metric(t("silver.emptied"), summary.emptied_cells)
    if not summary.steps:
        st.caption(t("silver.no_steps"))
    for step in summary.steps:
        title = t(f"rule_names.{step.code}")
        columns = plain(", ".join(step.columns))
        st.write(
            t(
                "silver.step",
                title=f"{title} ({columns})",
                changed=step.changed_rows,
                deleted=step.deleted_rows,
            )
        )
        st.code(";\n".join(step.sql), language="sql")


def _draw_last_apply(company: str) -> None:
    """What the last "apply" of this session changed."""
    applied: tuple[str, ApplyResult] | None = st.session_state.get(APPLIED)
    if applied is None or applied[0] != company or not applied[1].tables:
        st.caption(t("numbers.changed_none"))
        return
    for summary in applied[1].tables:
        with st.container(border=True):
            _draw_summary(summary)


def _draw_undo(client: ApiClient, company: str) -> None:
    """Go back to how things were before the last apply."""
    if not client.can_undo(company):
        return
    if st.button(t("numbers.undo"), key="undo_apply", help=t("numbers.undo_help")):
        try:
            client.undo_apply(company)
        except ApiError as error:
            st.error(error_text(error))
            return
        st.session_state.pop(APPLIED, None)
        st.toast(t("numbers.undone"))
        st.rerun()


def _draw_months(status: ModelStatus) -> None:
    """Which files of the same kind were joined, month after month."""
    for kind, tables in status.months.items():
        st.caption(
            t(
                "model.months_joined",
                count=len(tables),
                kind=t(f"model.kind_{kind}"),
                tables=", ".join(f"«{table_name(name)}»" for name in tables),
            )
        )


def _draw_overlap(client: ApiClient, company: str, overlap: MonthOverlap, key: str) -> None:
    """Ask whether a newer file replaces the days it shares with an older one, or adds."""
    st.write(
        t(
            "model.overlap",
            newer=table_name(overlap.newer_table),
            older=table_name(overlap.older_table),
            first=overlap.first.strftime("%d/%m/%Y"),
            last=overlap.last.strftime("%d/%m/%Y"),
        )
    )
    st.caption(t("model.overlap_help"))
    if overlap.add is None:
        st.caption(t("model.overlap_replaced"))
    else:
        st.write(t("model.overlap_decided_add" if overlap.add else "model.overlap_decided_replace"))
    buttons = st.container(horizontal=True)
    answer: bool | None = None
    if buttons.button(t("model.overlap_replace"), key=f"{key}_replace", type="primary"):
        answer = False
    if buttons.button(t("model.overlap_add"), key=f"{key}_add"):
        answer = True
    if answer is None:
        return
    request = MonthRequest(
        newer_table=overlap.newer_table, older_table=overlap.older_table, add=answer
    )
    try:
        client.decide_months(company, request)
    except ApiError as error:
        st.error(error_text(error))
    else:
        st.rerun()


def _draw_missing(client: ApiClient, company: str, status: ModelStatus) -> None:
    """Problems, and questions that only appeared after cleaning."""
    _draw_problems(status)
    _draw_months(status)
    # Answered ones stay, so the answer can be changed.
    for index, overlap in enumerate(status.overlaps):
        with st.container(border=True):
            _draw_overlap(client, company, overlap, key=f"month_{index}")
    for index, item in enumerate(status.relations):
        if item.accepted is None:
            with st.container(border=True):
                draw_relation(client, company, item, key=f"rel_{index}")
    if status.outdated and status.current:
        st.warning(t("model.outdated"))
    if status.build and not status.build.published:
        st.error(t("model.not_published"))


def _draw_actions(client: ApiClient, company: str, status: ModelStatus) -> None:
    build = status.current
    row = st.container(horizontal=True, vertical_alignment="center")
    with row:
        link_to("review", t("numbers.review"))
        if build:
            day = made_today(get_settings().validation.timezone).isoformat()
            st.download_button(
                t("numbers.download"),
                lambda: excel_report(company, build, status.control),
                file_name=t("numbers.report_file", company=company, day=day),
                mime=XLSX,
                icon=":material/download:",
                on_click="ignore",
                type="primary",
            )
            with st.popover(t("numbers.brief"), icon=":material/description:"):
                _draw_brief(client, company, build, status.control)
        _draw_undo(client, company)


def _draw_brief(
    client: ApiClient, company: str, build: GoldBuildInfo, control: ControlCheck | None
) -> None:
    """The one-page report for the client, with the name and color of their business."""
    st.caption(t("numbers.brief_help"))
    profile = report_profile(client, company)
    default = profile.name
    business = st.text_input(t("numbers.brief_name"), value=default, key=f"brief_{company}")
    st.caption(t("numbers.brief_profile"))
    brief_button(company, build, business or default, profile.color, control)


def brief_button(
    company: str, build: GoldBuildInfo, business: str, color: str, control: ControlCheck | None
) -> None:
    """Download the one-page report."""
    settings = get_settings()
    day = brief_file_day(settings.validation.timezone).isoformat()
    st.download_button(
        t("numbers.brief_download"),
        lambda: build_brief(
            build,
            business=business,
            t=t,
            currency=settings.currency_symbol,
            timezone=settings.validation.timezone,
            color=color,
            control=control,
        ).encode("utf-8"),
        file_name=t("numbers.brief_file", company=company, day=day),
        mime="text/html",
        icon=":material/download:",
        on_click="ignore",
        type="primary",
    )


def draw_numbers(client: ApiClient, company: str) -> None:
    """Draw the whole screen: cards, charts, and the detail in tabs."""
    draw_header("numbers")
    status = client.model_status(company)
    current = status.current
    if not current and not status.build and not client.list_tables(company):
        draw_empty(":material/monitoring:", "numbers", "upload", "empty.review_go")
        return
    if current:
        _draw_context(current)
        _draw_metrics(current)
        if status.control:
            draw_control(client, company, status.control)
    else:
        st.info(t("numbers.none"))
    _draw_missing(client, company, status)
    _draw_actions(client, company, status)
    if current:
        # On a phone the menu is hidden: without these nobody finds the other two screens.
        more = st.container(horizontal=True)
        with more:
            link_to("ask", t("numbers.ask"))
            link_to("owner", t("numbers.owner"))
        draw_orders(current)
    if current and current.charts:
        st.subheader(f":material/bar_chart: {t('numbers.charts')}")
        draw_charts(current.charts)
    if not status.build:
        return
    st.subheader(f":material/manage_search: {t('numbers.detail')}")
    quality, formulas, dictionary, changes = st.tabs(
        [t(f"numbers.tab_{name}") for name in ("quality", "formulas", "dictionary", "changes")]
    )
    with quality:
        _draw_tests(status.build)
    if current:
        with formulas:
            _draw_formulas(current)
        with dictionary:
            _draw_dictionary(current)
    with changes:
        _draw_last_apply(company)
