"""Advisor: what the data can answer, how tables connect and what to upload next."""

import streamlit as st

from dataguia.advisor import Advice, Recommendation, Relation
from dataguia.api.client import ApiClient
from explain import draw_explanation
from texts import column_name, plain, t, table_name


def _draw_relation(relation: Relation) -> None:
    left, right = table_name(relation.left_table), table_name(relation.right_table)
    with st.container(border=True):
        st.write(
            t(
                "advisor.relation",
                left_column=column_name(relation.left_table, relation.left_column),
                left_table=left,
                right_column=column_name(relation.right_table, relation.right_column),
                right_table=right,
            )
        )
        match = t(
            "advisor.match",
            percent=f"{relation.match_ratio:.0%}",
            left_table=left,
            right_table=right,
        )
        if relation.needs_question:
            st.warning(f"{match} {t('advisor.doubt')}")
        else:
            st.success(f"{match} {t('advisor.sure')}")
        st.caption(t(f"cardinality.{relation.cardinality}", left_table=left, right_table=right))
        if not relation.same_name:
            st.caption(t("advisor.different_names"))
        if relation.zeros_differ:
            st.caption(t("advisor.zeros"))
        for values, table, other in (
            (relation.only_left, left, right),
            (relation.only_right, right, left),
        ):
            if values:
                text = plain(", ".join(values))
                st.caption(t("advisor.only_left", table=table, other=other, values=text))


def _draw_recommendation(item: Recommendation) -> None:
    with st.container(border=True):
        st.write(f"**{t('advisor.recommendation', kind=t(f'kinds.{item.kind}'))}**")
        answers = t(f"advice.{item.from_kind}_{item.kind}")
        st.write(t("advisor.answers", answers=answers))
        if item.join_column:
            st.caption(t("advisor.join", column=plain(item.join_column)))
        else:
            concept = t(f"join_concepts.{item.join_concept}")
            st.caption(t("advisor.no_join", concept=concept, table=table_name(item.from_table)))


def draw_advisor(client: ApiClient, company: str) -> None:
    """Draw the whole screen."""
    st.title(t("advisor.title"))
    tables = client.list_tables(company)
    if not tables:
        st.info(t("advisor.empty"))
        return
    advice: Advice = client.advice(company)
    if not advice.kinds:
        st.info(t("advisor.unknown"))
    else:
        st.subheader(f":material/inventory_2: {t('advisor.have')}")
        for kind in advice.kinds:
            questions = t(f"questions.{kind}")
            st.write(t("advisor.have_kind", kind=t(f"kinds.{kind}"), questions=questions))
        st.subheader(f":material/lightbulb: {t('advisor.recommendations')}")
        if not advice.recommendations:
            st.success(t("advisor.nothing"))
        for item in advice.recommendations:
            _draw_recommendation(item)
    st.subheader(f":material/hub: {t('advisor.relations')}")
    if not advice.relations:
        st.info(t("advisor.no_relations"))
    for relation in advice.relations:
        _draw_relation(relation)
    draw_explanation(client, company, tables)
