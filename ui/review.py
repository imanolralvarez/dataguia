"""Step 2: what can be fixed, what needs an answer and what is worth knowing."""

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass

import streamlit as st

from assistant import Assistant
from cards import CardView, chosen_option, draw_samples
from dataguia.agent.models import finding_key, relation_key
from dataguia.api.client import ApiClient, ApiError
from dataguia.modeling.decisions import (
    Action,
    Card,
    DecisionRequest,
    Diagnosis,
    TableDecision,
    safe_cards,
)
from dataguia.modeling.gold_models import RelationStatus
from dataguia.modeling.review_models import Review
from groups import Group, group_cards
from relations import draw_relation
from steps import draw_empty, draw_header, go_to, link_to
from texts import error_text, finding_text, plain, t, table_name

_LATER = "review_later"
APPLIED = "last_apply"
UPLOAD_DAY = "upload_day"
"""Answer to the stock question: use the day the file was uploaded."""


@dataclass(frozen=True)
class _Question:
    """Something only the user can answer."""

    key: str
    draw: Callable[[], None]


class ReviewScreen:
    """Draws the review of a company."""

    def __init__(self, client: ApiClient, company: str, review: Review) -> None:
        self._client = client
        self._company = company
        self._review = review
        self._assistant = Assistant(client, company, review)
        self._safe = [(table, card) for table in review.tables for card in safe_cards(table)]
        self._safe_ids = {(table.table_id, card.finding.id) for table, card in self._safe}

    def draw(self) -> None:
        """Draw the four parts of the screen, after the quick path."""
        self._draw_quick_path()
        self._draw_ready()
        questions = self._questions()
        if questions:
            self._assistant.draw()
        self._draw_questions(questions)
        self._draw_notices()
        self._draw_apply(len(questions))

    def _cards(self) -> list[tuple[Diagnosis, Card]]:
        return [(table, card) for table in self._review.tables for card in table.cards]

    # ------------------------------------------------------------ quick path

    def _draw_quick_path(self) -> None:
        """Who only wants to see the numbers: the safe fixes and apply, in one click.

        The button says exactly what it does, and the questions keep their data as it is.
        """
        if self._review.applied:
            return
        pending = [(table, card) for table, card in self._safe if not card.decision]
        with st.container(border=True):
            st.markdown(f":material/bolt: **{t('review.quick_title')}**")
            st.caption(t("review.quick_help", count=len(pending)))
            if not st.button(t("review.quick"), key="quick_path", type="primary"):
                return
        request = DecisionRequest(action=Action.ACCEPT)
        try:
            if pending:
                self._client.decide_many(
                    self._company,
                    [
                        TableDecision(
                            table_id=tb.table_id, finding_id=c.finding.id, request=request
                        )
                        for tb, c in pending
                    ],
                )
            fresh = self._client.review(self._company)
        except ApiError as error:
            st.error(error_text(error))
            return
        self._review = fresh
        self._apply(None)

    # ------------------------------------------------------------ ready

    def _draw_ready(self) -> None:
        safe = self._safe
        options = [(table, card, card.finding.default_option) for table, card in safe]
        groups = group_cards((tb, card, option.id) for tb, card, option in options if option)
        # One line per fix, as the user reads them, not one per column.
        st.subheader(f":material/task_alt: {t('review.ready', count=len(groups))}")
        if not safe:
            st.caption(t("review.ready_none"))
            return
        st.write(t("review.ready_help"))
        for group in groups:
            st.write(f"- {group.text()}")
        label = t("review.accept_ready", count=len(groups))
        if st.button(label, key="accept_ready", type="primary"):
            request = DecisionRequest(action=Action.ACCEPT)
            try:
                self._client.decide_many(
                    self._company,
                    [
                        TableDecision(
                            table_id=table.table_id, finding_id=card.finding.id, request=request
                        )
                        for table, card in safe
                    ],
                )
            except ApiError as error:
                st.error(error_text(error))
            else:
                st.rerun()

    # ------------------------------------------------------------ questions

    def _questions(self) -> list[_Question]:
        """Connections first, because the numbers need them."""
        questions = [
            _Question(self._relation_key(item), lambda item=item: self._ask_relation(item))
            for item in self._review.relations
            if item.accepted is None
        ]
        if self._needs_stock_day():
            questions.append(_Question(self._stock_key(), self._ask_stock_day))
        for table, card in self._cards():
            is_safe = (table.table_id, card.finding.id) in self._safe_ids
            if card.decision is None and card.finding.options and not is_safe and not card.settled:
                view = CardView(self._client, self._company, table.table_id, card)
                key = finding_key(table.table_id, card.finding.id)
                draw = lambda view=view, table=table, key=key: self._ask(view, table, key)  # noqa: E731
                questions.append(_Question(key, draw))
        return questions

    def _draw_questions(self, questions: list[_Question]) -> None:
        st.subheader(f":material/contact_support: {t('review.questions', count=len(questions))}")
        if not questions:
            st.caption(t("review.questions_none"))
            return
        later: set[str] = st.session_state.setdefault(_LATER, set())
        pending = [question for question in questions if question.key not in later]
        if not pending:
            st.info(t("review.questions_later", count=len(questions)))
            if st.button(t("review.see_again"), key="see_again"):
                later.clear()
                st.rerun()
            return
        question = pending[0]
        with st.container(border=True):
            st.caption(t("review.question_of", left=len(pending)))
            question.draw()
            if st.button(t("review.later"), key=f"later_{question.key}"):
                later.add(question.key)
                st.rerun()

    def _ask(self, view: CardView, table: Diagnosis, key: str) -> None:
        self._assistant.draw_recommendation(key, table)
        view.draw_question(table.table_name)

    def _relation_key(self, item: RelationStatus) -> str:
        link = item.relation
        ends = (link.left_table, link.left_column, link.right_table, link.right_column)
        return "_".join((self._company, *ends))

    def _ask_relation(self, item: RelationStatus) -> None:
        self._assistant.draw_recommendation(relation_key(item.relation))
        st.write(f"**{t('review.relation_question')}**")
        draw_relation(self._client, self._company, item, key="review")

    def _stock_key(self) -> str:
        return f"stock_{self._company}_{self._review.stock_table}"

    def _stock_answer(self) -> dt.date | str | None:
        answer: dt.date | str | None = st.session_state.get(self._stock_key())
        return answer or self._review.stock_date

    def _needs_stock_day(self) -> bool:
        table = self._review.stock_table
        out = any(
            item.accepted is False
            and table in (item.relation.left_table, item.relation.right_table)
            for item in self._review.relations
        )
        return table is not None and not out and self._stock_answer() is None

    def _ask_stock_day(self) -> None:
        st.write(f"**{t('review.stock_day', table=table_name(self._review.stock_table))}**")
        st.caption(t("review.stock_day_help"))
        day = st.date_input(t("review.pick_day"), value=None, key="stock_date", format="DD/MM/YYYY")
        if day:
            st.session_state[self._stock_key()] = day
            st.rerun()
        if st.button(t("review.upload_day"), key="stock_upload_day"):
            st.session_state[self._stock_key()] = UPLOAD_DAY
            st.rerun()

    # ------------------------------------------------------------ notices

    def _draw_notices(self) -> None:
        notices = [
            (table, card)
            for table, card in self._cards()
            if card.decision is None and not card.finding.options and not card.settled
        ]
        count = len(notices) + len(self._review.unused_tables)
        if not count:
            return
        st.subheader(f":material/info: {t('review.notices', count=count)}")
        for name in self._review.unused_tables:
            st.info(t("review.unused_table", table=table_name(name)))
        for table, card in notices:
            title = f"{table_name(table.table_name)}: {finding_text(card.finding, 'title')}"
            with st.expander(title):
                st.write(finding_text(card.finding, "message"))
                st.caption(finding_text(card.finding, "why"))

    # ------------------------------------------------------------ apply

    def _draw_apply(self, unanswered: int) -> None:
        st.subheader(f":material/checklist: {t('review.summary')}")
        decided = [(table, card) for table, card in self._cards() if card.decision]
        changes = [pair for pair in decided if pair[1].decision.action is not Action.IGNORE]
        if not changes:
            st.write(t("review.no_changes"))
        chosen = [(table, card, chosen_option(card)) for table, card in changes]
        for group in group_cards((tb, card, o.id if o else None) for tb, card, o in chosen):
            self._draw_group(group)
        ignored = len(decided) - len(changes)
        if ignored:
            st.caption(t("review.ignored", count=ignored))
        answer = self._stock_answer()
        if answer == UPLOAD_DAY:
            st.write(f"- {t('review.stock_upload_day')}")
        elif isinstance(answer, dt.date):
            st.write(f"- {t('review.stock_is', day=answer.strftime('%d/%m/%Y'))}")
        if unanswered:
            st.warning(t("review.unanswered", count=unanswered))
        if self._review.applied and answer in (None, UPLOAD_DAY, self._review.stock_date):
            st.success(t("review.applied"))
            link_to("numbers", t("review.see_numbers"))
            return
        self._draw_measure()
        st.caption(t("review.apply_help"))
        if st.button(t("review.apply"), key="apply", type="primary"):
            self._apply(answer if isinstance(answer, dt.date) else None)

    def _draw_measure(self) -> None:
        """Exact effect on each table. It takes a moment, so only on demand."""
        section = st.expander(
            t("review.measure"), key=f"measure_{self._review.token}", on_change="rerun"
        )
        if not section.open:
            return
        with section, st.spinner(t("review.measuring")):
            for change in self._client.changes(self._company):
                st.write(f"**{table_name(change.table_name)}**")
                st.write(
                    t(
                        "cards.preview_result",
                        changed=change.changed_rows,
                        deleted=change.deleted_rows,
                        emptied=change.emptied_cells,
                    )
                )
                draw_samples(change)

    def _draw_group(self, group: Group) -> None:
        """What will change, what will be lost and how to undo it, on one row."""
        own = [card for card in group.cards if card.decision and not card.decision.from_rule]
        key = f"{group.table.table_id}_{group.cards[0].finding.id}"
        row = st.container(horizontal=True, vertical_alignment="center", gap="small")
        row.markdown(f":material/check_small: {group.text()}", width="stretch")
        undo = own and row.button(
            t("cards.undo"), key=f"undo_{key}", type="tertiary", icon=":material/undo:"
        )
        for card in group.cards:
            option = chosen_option(card)
            if option and option.loses:
                st.warning(t("cards.loses", values=plain(", ".join(option.loses[:10]))))
        if any(card.decision and card.decision.from_rule for card in group.cards):
            st.caption(t("cards.from_rule"))
        if undo:
            try:
                for card in own:
                    self._client.undo(self._company, group.table.table_id, card.finding.id)
            except ApiError as error:
                st.error(error_text(error))
            else:
                st.rerun()

    def _apply(self, stock_date: dt.date | None) -> None:
        try:
            with st.status(t("review.applying")):
                result = self._client.apply(self._company, self._review.token, stock_date)
        except ApiError as error:
            st.error(error_text(error))
            return
        st.session_state[APPLIED] = (self._company, result)
        go_to("numbers")


def draw_review(client: ApiClient, company: str) -> None:
    """Draw the whole screen."""
    draw_header("review")
    review = client.review(company)
    if not review.tables:
        draw_empty(":material/upload_file:", "review", "upload", "empty.review_go")
        return
    ReviewScreen(client, company, review).draw()
