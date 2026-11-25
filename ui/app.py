"""Streamlit UI. Run with ``uv run streamlit run ui/app.py``.

Each screen is a page with its own address, so only the open one asks the API for data.

Every visible text comes from ``locales/``; data always comes from the API.
"""

from collections.abc import Callable

import streamlit as st

from advisor import draw_advisor
from cards import draw_cards
from dataguia.api.client import ApiClient, ApiError
from dataguia.modeling.decisions import Diagnosis, SilverSummary
from dataguia.settings import Locale, get_settings
from dataguia.storage.uploads import TableInfo
from model import draw_model
from texts import error_text, finding_text, plain, t

DEFAULT_COMPANY = "mi-empresa"

settings = get_settings()
if "locale" not in st.session_state:
    st.session_state.locale = settings.default_locale.value


def draw_upload(client: ApiClient, company: str) -> None:
    """Upload form."""
    st.subheader(t("upload.title"))
    with st.form("upload", clear_on_submit=True):
        file = st.file_uploader(t("upload.label"), type=["xlsx", "csv", "json"])
        submitted = st.form_submit_button(t("upload.button"))
    if not (submitted and file):
        return
    try:
        result = client.upload(company, file.name, file.getvalue())
    except ApiError as error:
        st.error(error_text(error))
    else:
        name = plain(result.original_name)
        st.success(t("upload.success", name=name, count=len(result.tables)))


def draw_preview(client: ApiClient, company: str, table: TableInfo) -> None:
    """First rows, exactly as they came in the file."""
    preview = client.preview_table(company, table.id)
    columns = zip(*preview.rows, strict=True) if preview.rows else [[]] * len(preview.columns)
    st.dataframe(dict(zip(preview.columns, map(list, columns), strict=True)), hide_index=True)


def draw_table(client: ApiClient, company: str, table: TableInfo, diagnosis: Diagnosis) -> None:
    """Origin, first rows and column details."""
    if table.header_row is None:
        st.caption(t("tables.origin_no_header", rows=table.row_count))
    else:
        st.caption(t("tables.origin", rows=table.row_count, header=table.header_row))
    section = st.expander(t("tables.preview"), key=f"rows_{table.id}", on_change="rerun")
    if section.open:
        with section:
            draw_preview(client, company, table)
    with st.expander(t("tables.columns")):
        st.caption(t("tables.renamed"))
        profiles = diagnosis.columns
        st.dataframe(
            {
                t("columns.original"): [p.original for p in profiles],
                t("columns.name"): [p.name for p in profiles],
                t("columns.type"): [t(f"types.{p.type}") for p in profiles],
                t("columns.confidence"): [f"{p.confidence:.0%}" for p in profiles],
                t("columns.empty"): [f"{p.null_ratio:.0%}" for p in profiles],
                t("columns.distinct"): [p.distinct for p in profiles],
                t("columns.minimum"): [p.minimum for p in profiles],
                t("columns.maximum"): [p.maximum for p in profiles],
                t("columns.top"): [", ".join(p.top_values) for p in profiles],
                t("columns.exceptions"): [", ".join(p.exceptions) for p in profiles],
            },
            hide_index=True,
        )


def draw_score(diagnosis: Diagnosis) -> None:
    """Quality score, its parts and the kind of table."""
    st.subheader(t("score.title"))
    if diagnosis.kind:
        columns = plain(", ".join(diagnosis.kind_evidence))
        st.write(t("score.kind", kind=t(f"kinds.{diagnosis.kind}"), columns=columns))
    else:
        st.write(t("score.no_kind"))
    score = diagnosis.score
    total, *parts = st.columns(5)
    total.metric(t("score.label"), f"{score.total} / 100")
    for column, name in zip(parts, diagnosis.weights, strict=True):
        value = getattr(score, name)
        column.metric(t(f"score.{name}"), f"{value:.0%}", help=t(f"score.{name}_help"))
    with st.expander(t("score.how")):
        weights = {name: f"{weight:.0%}" for name, weight in diagnosis.weights.items()}
        st.write(t("score.explanation", **weights))


def draw_summary(summary: SilverSummary, diagnosis: Diagnosis) -> None:
    """Before and after of the clean version."""
    st.success(t("silver.done"))
    quality, rows, changed, emptied = st.columns(4)
    before, after = summary.score_before.total, summary.score_after.total
    quality.metric(t("silver.score"), f"{after} / 100", delta=after - before)
    rows.metric(
        t("silver.rows"), summary.rows_after, delta=summary.rows_after - summary.rows_before or None
    )
    changed.metric(t("silver.changed"), summary.changed_rows)
    emptied.metric(t("silver.emptied"), summary.emptied_cells)
    if not summary.steps:
        st.info(t("silver.no_steps"))
        return
    findings = {card.finding.id: card.finding for card in diagnosis.cards}
    with st.expander(t("silver.steps")):
        for step in summary.steps:
            finding = findings.get(step.finding_id)
            title = finding_text(finding, "title") if finding else ""
            st.write(
                t(
                    "silver.step",
                    title=title,
                    changed=step.changed_rows,
                    deleted=step.deleted_rows,
                )
            )
            st.code(";\n".join(step.sql), language="sql")


def draw_silver(client: ApiClient, company: str, diagnosis: Diagnosis) -> None:
    """Button that creates the clean version."""
    st.subheader(t("silver.title"))
    st.write(t("silver.explanation"))
    if not st.button(t("silver.button"), key=f"build_{diagnosis.table_id}", type="primary"):
        return
    try:
        summary = client.build_silver(company, diagnosis.table_id)
    except ApiError as error:
        st.error(error_text(error))
    else:
        draw_summary(summary, diagnosis)


def draw_data(client: ApiClient, company: str) -> None:
    """Upload, diagnosis, cards and clean version."""
    draw_upload(client, company)
    tables = client.list_tables(company)
    if not tables:
        st.info(t("upload.empty"))
        return
    st.subheader(t("tables.title"))
    by_id = {table.id: table for table in reversed(tables)}
    selected = st.selectbox(
        t("tables.label"), list(by_id), format_func=lambda table_id: by_id[table_id].name
    )
    diagnosis = client.diagnose(company, selected)
    draw_table(client, company, by_id[selected], diagnosis)
    draw_score(diagnosis)
    draw_cards(client, company, diagnosis)
    draw_silver(client, company, diagnosis)


def draw_rules(client: ApiClient, company: str) -> None:
    """Remembered decisions."""
    rules = client.list_rules(company)
    if not rules:
        st.info(t("rules.none"))
    for rule in rules:
        text, button = st.columns([4, 1])
        decision = t(f"cards.decided_{rule.action}")
        text.write(
            f"{decision}: {t(f'rule_names.{rule.code}')} ({plain(', '.join(rule.finding_columns))})"
        )
        if button.button(t("rules.delete"), key=f"rule_{rule.id}"):
            client.delete_rule(company, rule.id)
            st.rerun()


def draw_audit(client: ApiClient, company: str) -> None:
    """Audit log and its export."""
    st.write(t("audit_view.explanation"))
    entries = client.list_audit(company)
    st.dataframe(
        {
            t("audit_view.when"): [e.created_at for e in entries],
            t("audit_view.who"): [e.user for e in entries],
            t("audit_view.what"): [t(f"audit.{e.action}") for e in entries],
            t("audit_view.detail"): [str(e.detail) for e in entries],
            "SQL": [e.sql for e in entries],
        },
        hide_index=True,
    )
    # The script is only made when the user asks for it.
    st.download_button(
        t("audit_view.download"),
        lambda: client.audit_sql(company),
        file_name=f"{company}.sql",
        mime="application/sql",
        on_click="ignore",
    )


def build_pages(client: ApiClient, company: str) -> list[st.Page]:
    """Every screen. The address is the same in every language."""

    def page(path: str, title: str, draw: Callable[[], None], default: bool = False) -> st.Page:
        def safe_draw() -> None:
            try:
                draw()
            except ApiError as error:
                st.error(error_text(error))

        return st.Page(safe_draw, title=title, url_path=path, default=default)

    return [
        page("data", t("data_tab"), lambda: draw_data(client, company), default=True),
        page("model", t("model.title"), lambda: draw_model(client, company)),
        page(
            "advisor",
            t("advisor.title"),
            lambda: draw_advisor(client, company, client.list_tables(company)),
        ),
        page("rules", t("rules.title"), lambda: draw_rules(client, company)),
        page("audit", t("audit_view.title"), lambda: draw_audit(client, company)),
    ]


def main() -> None:
    """Draw the page."""
    st.set_page_config(page_title=t("app.title"), page_icon="📊", layout="wide")
    with st.sidebar:
        st.selectbox(
            t("language.label"),
            options=[locale.value for locale in Locale],
            format_func=lambda code: t(f"language.{code}"),
            key="locale",
        )
        company = st.text_input(
            t("company.label"), value=DEFAULT_COMPANY, help=t("company.help")
        ).strip()
    client = ApiClient(settings.api_base_url)
    current = st.navigation(build_pages(client, company), position="top")
    st.title(t("app.title"))
    st.write(t("app.tagline"))
    if client.health() is None:
        st.error(t("health.api_down", url=settings.api_base_url))
        return
    current.run()


main()
