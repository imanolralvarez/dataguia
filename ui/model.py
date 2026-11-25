"""Model tab: connections, build, quality tests, metrics and dictionary."""

import streamlit as st

from dataguia.api.client import ApiClient, ApiError
from dataguia.modeling.gold_models import (
    GoldBuildInfo,
    ModelStatus,
    QualityResult,
    RelationRequest,
    RelationStatus,
)
from dataguia.settings import get_settings
from texts import error_text, plain, t

METRICS_PER_ROW = 3
MONEY = frozenset({"net_sales", "returns", "average_ticket", "gross_margin", "expenses"})


def _draw_problems(status: ModelStatus) -> None:
    for problem in status.problems:
        text = t(
            f"model_problems.{problem.code}",
            table=plain(problem.table),
            column=plain(problem.column),
        )
        (st.error if problem.blocking else st.warning)(text)


def _draw_relation(client: ApiClient, company: str, item: RelationStatus, index: int) -> None:
    relation = item.relation
    with st.container(border=True):
        left, right = plain(relation.left_table), plain(relation.right_table)
        st.write(
            t(
                "advisor.relation",
                left_column=plain(relation.left_column),
                left_table=left,
                right_column=plain(relation.right_column),
                right_table=right,
            )
        )
        percent = f"{relation.match_ratio:.0%}"
        st.caption(t("advisor.match", percent=percent, left_table=left, right_table=right))
        if relation.zeros_differ:
            st.caption(t("model.zeros"))
        if item.accepted is not None:
            st.write(t("model.confirmed" if item.accepted else "model.rejected"))
        yes, no, _ = st.columns([1, 1, 3])
        answer: bool | None = None
        if yes.button(t("model.yes"), key=f"rel_yes_{index}", type="primary"):
            answer = True
        if no.button(t("model.no"), key=f"rel_no_{index}"):
            answer = False
        if answer is None:
            return
        request = RelationRequest(
            left_table=relation.left_table,
            left_column=relation.left_column,
            right_table=relation.right_table,
            right_column=relation.right_column,
            accepted=answer,
        )
        try:
            client.decide_relation(company, request)
        except ApiError as error:
            st.error(error_text(error))
        else:
            st.rerun()


def _draw_metrics(build: GoldBuildInfo) -> None:
    for start in range(0, len(build.metrics), METRICS_PER_ROW):
        columns = st.columns(METRICS_PER_ROW)
        for column, metric in zip(
            columns, build.metrics[start : start + METRICS_PER_ROW], strict=False
        ):
            if metric.value is None:
                text = "—"
            elif metric.id in MONEY:
                text = f"{get_settings().currency_symbol} {metric.value:,.2f}"
            else:
                text = f"{metric.value:,.0f}"
            help_text = t(f"metrics.{metric.id}.help")
            if metric.coverage is not None:
                help_text += " " + t("model.coverage", percent=f"{metric.coverage:.0%}")
            column.metric(t(f"metrics.{metric.id}.name"), text, help=help_text)
            if metric.coverage is not None:
                column.caption(t("model.coverage", percent=f"{metric.coverage:.0%}"))
    with st.expander(t("model.formulas")):
        for metric in build.metrics:
            st.write(f"**{t(f'metrics.{metric.id}.name')}**: {t(f'metrics.{metric.id}.help')}")
            st.code(metric.sql, language="sql")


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
    with st.expander(t("model.dictionary")):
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


def _draw_build(client: ApiClient, company: str, status: ModelStatus) -> None:
    st.subheader(t("model.build_title"))
    st.write(t("model.build_explanation"))
    day = None
    if status.has_stock:
        known = status.current.stock_date if status.current else None
        day = st.date_input(
            t("model.stock_date"), value=known, key="stock_date", format="DD/MM/YYYY"
        )
        st.caption(t("model.stock_date_help"))
    blocked = any(problem.blocking for problem in status.problems)
    if st.button(t("model.build"), key="build_model", type="primary", disabled=blocked):
        try:
            client.build_model(company, day)
        except ApiError as error:
            st.error(error_text(error))
        else:
            st.rerun()


def draw_model(client: ApiClient, company: str) -> None:
    """Draw the whole tab."""
    status = client.model_status(company)
    st.write(t("model.intro"))
    _draw_problems(status)
    if status.relations:
        st.subheader(t("model.relations"))
        for index, item in enumerate(status.relations):
            _draw_relation(client, company, item, index)
    _draw_build(client, company, status)
    if status.build is None:
        return
    if status.outdated:
        st.warning(t("model.outdated"))
    if not status.build.published:
        st.error(t("model.not_published"))
    st.subheader(t("model.tests"))
    _draw_tests(status.build)
    if status.current:
        st.subheader(t("model.metrics"))
        _draw_metrics(status.current)
        _draw_dictionary(status.current)
