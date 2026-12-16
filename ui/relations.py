"""The question "do these two tables connect?"."""

import streamlit as st

from dataguia.api.client import ApiClient, ApiError
from dataguia.modeling.gold_models import RelationRequest, RelationStatus
from texts import column_name, error_text, t, table_name


def answer_relation(client: ApiClient, company: str, item: RelationStatus, accepted: bool) -> None:
    """Save whether the two tables connect, and draw the screen again."""
    relation = item.relation
    request = RelationRequest(
        left_table=relation.left_table,
        left_column=relation.left_column,
        right_table=relation.right_table,
        right_column=relation.right_column,
        accepted=accepted,
    )
    try:
        client.decide_relation(company, request)
    except ApiError as error:
        st.error(error_text(error))
    else:
        st.rerun()


def draw_relation(client: ApiClient, company: str, item: RelationStatus, key: str) -> None:
    """Explain the connection, and ask whether it is right."""
    relation = item.relation
    left, right = table_name(relation.left_table), table_name(relation.right_table)
    st.write(
        t(
            "advisor.relation",
            left_column=column_name(relation.left_table, relation.left_column),
            left_table=left,
            right_column=column_name(relation.right_table, relation.right_column),
            right_table=right,
        )
    )
    percent = f"{relation.match_ratio:.0%}"
    st.caption(t("advisor.match", percent=percent, left_table=left, right_table=right))
    if relation.zeros_differ:
        st.caption(t("model.zeros"))
    if item.accepted is not None:
        st.write(t("model.confirmed" if item.accepted else "model.rejected"))
    buttons = st.container(horizontal=True)
    if buttons.button(t("model.yes"), key=f"{key}_yes", type="primary"):
        answer_relation(client, company, item, accepted=True)
    if buttons.button(t("model.no"), key=f"{key}_no"):
        answer_relation(client, company, item, accepted=False)
