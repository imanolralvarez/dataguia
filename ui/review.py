"""Step 2: one question at a time, and then a single approval of everything."""

import datetime as dt

import streamlit as st

from cards import chosen_option, draw_samples
from dataguia.agent.models import relation_key
from dataguia.api.client import ApiClient, ApiError
from dataguia.modeling.decisions import (
    ASKED_ONCE,
    Action,
    Card,
    DecisionRequest,
    Diagnosis,
    TableDecision,
    safe_cards,
)
from dataguia.modeling.gold_models import RelationStatus, is_sure
from dataguia.modeling.review_models import Review
from groups import Group, group_cards
from protection import draw_left_out, draw_personal_hint
from questions import (
    UPLOAD_DAY,
    Question,
    about_finding,
    about_relation,
    about_stock,
    draw_own_words,
    draw_question,
)
from relations import answer_relation
from steps import draw_empty, draw_header, go_to, link_to
from texts import error_text, finding_text, plain, t, table_name

_LATER = "review_later"
_SEEN = "review_seen"
APPLIED = "last_apply"


class ReviewScreen:
    """Draws the review of a company: a question, or the approval when there are none left."""

    def __init__(self, client: ApiClient, company: str, review: Review) -> None:
        self._client = client
        self._company = company
        self._review = review
        self._safe = [(table, card) for table in review.tables for card in safe_cards(table)]
        self._safe_ids = {(table.table_id, card.finding.id) for table, card in self._safe}
        self._fixes = group_cards(
            (table, card, option.id)
            for table, card in self._safe
            if (option := card.finding.default_option)
        )
        self._joins = [item for item in review.relations if is_sure(item)]

    def draw(self) -> None:
        """Draw the screen."""
        questions = self._questions()
        later: set[str] = st.session_state.setdefault(_LATER, set())
        pending = [question for question in questions if question.key not in later]
        if pending:
            self._draw_lead()
            self._draw_pending(pending, later)
            self._draw_fixes_preview()
        else:
            st.session_state.pop(_SEEN, None)
            self._draw_approval(skipped=len(questions))
        self._draw_notices()

    def _cards(self) -> list[tuple[Diagnosis, Card]]:
        return [(table, card) for table in self._review.tables for card in table.cards]

    # ------------------------------------------------------------ questions

    def _questions(self) -> list[Question]:
        """Connections first, because the numbers need them."""
        client, company = self._client, self._company
        questions = [
            about_relation(client, company, item)
            for item in self._review.relations
            if item.accepted is None and not is_sure(item)
        ]
        if self._needs_stock_day():
            questions.append(about_stock(self._stock_key(), self._answer_stock))
        for table, card in self._cards():
            is_safe = (table.table_id, card.finding.id) in self._safe_ids
            if card.decision is None and card.finding.options and not is_safe and not card.settled:
                questions.append(about_finding(client, company, table, card))
        return questions

    def _draw_lead(self) -> None:
        fixes = len(self._fixes) + len(self._joins)
        st.write(
            t(
                "review.lead" if fixes else "review.lead_ask",
                tables=len(self._review.tables),
                rows=f"{sum(table.row_count for table in self._review.tables):,}",
                fixes=fixes,
            )
        )

    def _draw_pending(self, pending: list[Question], later: set[str]) -> None:
        question = pending[0]
        # What was asked in this visit, to say "question 2 of 5".
        seen: set[str] = st.session_state.setdefault(_SEEN, set())
        left = {item.key for item in pending}
        seen |= left
        number, total = len(seen - left) + 1, len(seen)
        text = t("review.progress", number=number, total=total)
        st.progress((number - 1) / total, text=text)
        with st.container(border=True):
            unsure = draw_question(self._client, self._company, question)
            with st.expander(t("review.help_me"), icon=":material/help:"):
                st.write(question.how)
            # Outside the box above: sending closes it, and what was understood was hidden.
            draw_own_words(self._client, self._company, question)
        if unsure:
            later.add(question.key)
            st.rerun()
        skip = st.button(t("review.skip"), key="skip", type="tertiary", help=t("review.skip_help"))
        if skip:
            later |= left
            st.rerun()

    def _stock_key(self) -> str:
        return f"stock_{self._company}_{self._review.stock_table}"

    def _stock_answer(self) -> dt.date | str | None:
        answer: dt.date | str | None = st.session_state.get(self._stock_key())
        return answer or self._review.stock_date

    def _answer_stock(self, answer: dt.date | str) -> None:
        st.session_state[self._stock_key()] = answer
        st.rerun()

    def _needs_stock_day(self) -> bool:
        table = self._review.stock_table
        out = any(
            item.accepted is False
            and table in (item.relation.left_table, item.relation.right_table)
            for item in self._review.relations
        )
        return table is not None and not out and self._stock_answer() is None

    # ------------------------------------------------------------ approval

    def _draw_approval(self, skipped: int) -> None:
        answer = self._stock_answer()
        same_stock = answer in (None, UPLOAD_DAY, self._review.stock_date)
        applied = self._review.applied and same_stock and not self._safe and not self._joins
        if applied:
            st.success(t("review.applied"), icon=":material/check_circle:")
            link_to("numbers", t("review.see_numbers"))
        else:
            st.subheader(t("review.ready_title"))
            st.write(t("review.ready_help"))
        if skipped:
            row = st.container(horizontal=True, vertical_alignment="center")
            row.markdown(f":material/help: {t('review.skipped', count=skipped)}", width="stretch")
            if row.button(t("review.answer_now"), key="answer_now"):
                st.session_state[_LATER].clear()
                st.rerun()
        if not applied and st.button(
            t("review.approve"), key="approve", type="primary", icon=":material/check:"
        ):
            self._approve(answer if isinstance(answer, dt.date) else None)
        self._draw_fixes()
        self._draw_answers(answer)
        self._draw_same()
        if not applied:
            self._draw_measure()

    def _draw_fixes_preview(self) -> None:
        """While there are questions, only for who wants to look."""
        if not self._fixes and not self._joins:
            return
        count = len(self._fixes) + len(self._joins)
        title = f"{t('review.fixes')} ({count})"
        with st.expander(title, icon=":material/auto_fix_high:"):
            for group in self._fixes:
                st.write(f"- {group.text()}")
            for item in self._joins:
                st.write(f"- {self._join_text(item)}")

    def _draw_fixes(self) -> None:
        if not self._fixes and not self._joins:
            return
        st.markdown(f"**{t('review.fixes')}**")
        st.caption(t("review.ready_help_fixes"))
        for group in self._fixes:
            key = f"{group.table.table_id}_{group.cards[0].finding.id}"
            if self._line(group.text(), t("review.leave_out"), f"leave_out_{key}"):
                self._leave_out(group)
        for item in self._joins:
            key = f"split_{relation_key(item.relation)}"
            if self._line(self._join_text(item), t("review.relation_no"), key):
                answer_relation(self._client, self._company, item, accepted=False)

    @staticmethod
    def _line(text: str, label: str, key: str, icon: str = ":material/check_small:") -> bool:
        """What will happen, and the button to change it."""
        what, change = st.columns([4, 1], vertical_alignment="center")
        what.markdown(f"{icon} {text}")
        return change.button(label, key=key, type="tertiary")

    @staticmethod
    def _join_text(item: RelationStatus) -> str:
        link = item.relation
        text = t(
            "review.join",
            left=table_name(link.left_table),
            right=table_name(link.right_table),
            percent=f"{link.match_ratio:.0%}",
        )
        return f"{text} {t('model.zeros')}" if link.zeros_differ else text

    def _leave_out(self, group: Group) -> None:
        request = DecisionRequest(action=Action.IGNORE)
        decisions = [
            TableDecision(
                table_id=group.table.table_id, finding_id=card.finding.id, request=request
            )
            for card in group.cards
        ]
        try:
            self._client.decide_many(self._company, decisions)
        except ApiError as error:
            st.error(error_text(error))
        else:
            st.rerun()

    def _draw_answers(self, stock: dt.date | str | None) -> None:
        """Every answer, and the button to change it."""
        changes = [
            (table, card, option.id if (option := chosen_option(card)) else None)
            for table, card in self._cards()
            if card.decision and card.decision.action is not Action.IGNORE and not card.settled
        ]
        groups = group_cards(changes)
        answered = [item for item in self._review.relations if item.accepted is not None]
        if not (groups or answered or stock):
            return
        st.markdown(f"**{t('review.answers')}**")
        for item in answered:
            self._draw_join(item)
        if stock:
            text = (
                t("review.stock_is", day=stock.strftime("%d/%m/%Y"))
                if isinstance(stock, dt.date)
                else t("review.stock_upload_day")
            )
            chosen_here = self._stock_key() in st.session_state
            if not chosen_here:
                st.markdown(f":material/check_small: {text}")
            elif self._line(text, t("review.change"), "change_stock"):
                del st.session_state[self._stock_key()]
                st.rerun()
        for group in groups:
            self._draw_group(group, group.text())

    def _draw_join(self, item: RelationStatus) -> None:
        link = item.relation
        key = f"join_{relation_key(link)}"
        if item.accepted:
            if self._line(self._join_text(item), t("review.relation_no"), key):
                answer_relation(self._client, self._company, item, accepted=False)
            return
        left, right = table_name(link.left_table), table_name(link.right_table)
        text = t("review.not_joined", left=left, right=right)
        if self._line(text, t("review.join_again"), key, ":material/remove:"):
            answer_relation(self._client, self._company, item, accepted=True)

    def _draw_same(self) -> None:
        """What the owner decided to leave as it is."""
        same = [
            Group(table, None, card.finding.code, [card])
            for table, card in self._cards()
            if card.decision and card.decision.action is Action.IGNORE and not card.settled
        ]
        if not same:
            return
        with st.expander(t("review.same", count=len(same)), icon=":material/remove:"):
            for group in same:
                title = finding_text(group.cards[0].finding, "title")
                self._draw_group(group, f"{table_name(group.table.table_name)}: {title}")

    def _draw_group(self, group: Group, text: str) -> None:
        """One line for an answer, what it erases and how to change it."""
        # Own SQL is for one file, even about something that is asked once.
        for_all = group.code in ASKED_ONCE and any(
            card.decision and card.decision.from_rule for card in group.cards
        )
        own = [
            card
            for card in group.cards
            if card.decision and (for_all or not card.decision.from_rule)
        ]
        key = f"undo_{group.table.table_id}_{group.cards[0].finding.id}"
        if not own:
            st.markdown(f":material/check_small: {text}")
        undo = bool(own) and self._line(text, t("review.change"), key)
        for card in group.cards:
            option = chosen_option(card)
            if option and option.loses:
                st.caption(t("cards.loses", values=plain(", ".join(option.loses[:10]))))
        if for_all:
            st.caption(t("review.every_month"))
        elif len(own) < len(group.cards):
            st.caption(t("cards.from_rule"))
        if undo:
            try:
                for card in own:
                    self._client.undo(self._company, group.table.table_id, card.finding.id)
            except ApiError as error:
                st.error(error_text(error))
            else:
                st.rerun()

    def _draw_measure(self) -> None:
        """Exact effect on each table. It takes a moment, so only on demand."""
        section = st.expander(
            t("review.measure"), key=f"measure_{self._review.token}", on_change="rerun"
        )
        if not section.open:
            return
        with section, st.spinner(t("review.measuring")):
            for change in self._client.changes(self._company, accept_safe=True):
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

    def _approve(self, stock_date: dt.date | None) -> None:
        try:
            with st.status(t("review.applying")):
                result = self._client.apply(
                    self._company, self._review.token, stock_date, accept_safe=True
                )
        except ApiError as error:
            st.error(error_text(error))
            return
        st.session_state[APPLIED] = (self._company, result)
        go_to("numbers")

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
        with st.expander(t("review.notices", count=count), icon=":material/info:"):
            for name in self._review.unused_tables:
                st.write(f"- {t('review.unused_table', table=table_name(name))}")
            for table, card in notices:
                message = finding_text(card.finding, "message")
                st.write(f"- **{table_name(table.table_name)}.** {message}")
                st.caption(finding_text(card.finding, "why"))


def draw_review(client: ApiClient, company: str) -> None:
    """Draw the whole screen."""
    draw_header("review")
    review = client.review(company)
    if not review.tables:
        draw_empty(":material/upload_file:", "review", "upload", "empty.review_go")
        return
    draw_left_out(company)
    draw_personal_hint(client, company)
    ReviewScreen(client, company, review).draw()
