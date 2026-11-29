"""Detail of each table: origin, first rows, columns, score and every card."""

import streamlit as st

from cards import draw_cards
from dataguia.api.client import ApiClient
from dataguia.modeling.decisions import Diagnosis
from dataguia.storage.uploads import TableInfo
from texts import plain, t, table_labels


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


def draw_tables(client: ApiClient, company: str) -> None:
    """Draw the whole screen."""
    st.title(t("tables.title"))
    tables = client.list_tables(company)
    if not tables:
        st.info(t("upload.empty"))
        return
    by_id = {table.id: table for table in reversed(tables)}
    labels = table_labels((table.name, table.sheet) for table in tables)
    selected = st.selectbox(
        t("tables.label"),
        list(by_id),
        format_func=lambda table_id: labels.get(by_id[table_id].name, by_id[table_id].name),
        key="table",
    )
    diagnosis = client.diagnose(company, selected)
    draw_table(client, company, by_id[selected], diagnosis)
    draw_score(diagnosis)
    draw_cards(client, company, diagnosis)
