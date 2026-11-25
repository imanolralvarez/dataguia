"""Confirmation cards: what was found, why it matters and what to do about it."""

from collections.abc import Callable

import streamlit as st

from dataguia.api.client import ApiClient, ApiError
from dataguia.modeling.decisions import Action, Card, DecisionRequest, Diagnosis
from dataguia.validation import Finding, FixOption, Severity
from texts import error_text, finding_text, fix_label, plain, t

SEVERITY_ICONS = {
    Severity.CRITICAL: "🔴",
    Severity.HIGH: "🟠",
    Severity.MEDIUM: "🟡",
    Severity.LOW: "⚪",
}


def _safely(action: Callable[[], None]) -> bool:
    """Run an API call and show its error, if any."""
    try:
        action()
    except ApiError as error:
        st.error(error_text(error))
        return False
    return True


class CardView:
    """Draws one card and sends the user's decision."""

    def __init__(self, client: ApiClient, company: str, table: str, card: Card) -> None:
        self._client = client
        self._company = company
        self._table = table
        self._card = card
        self._finding: Finding = card.finding
        self._key = f"{table}_{card.finding.id}"

    def draw(self) -> None:
        """Draw the card. Pending cards are open if they need an answer."""
        finding, decision = self._finding, self._card.decision
        icon = "✅" if decision else SEVERITY_ICONS[finding.severity]
        title = f"{icon} {finding_text(finding, 'title')}"
        count = t("cards.affected", count=finding.affected_rows)
        with st.expander(f"{title} · {t(f'severity.{finding.severity}')} · {count}"):
            st.write(finding_text(finding, "message"))
            st.caption(f"{t('cards.why')}: {finding_text(finding, 'why')}")
            self._examples()
            if decision:
                self._decided()
            else:
                self._proposal()
                self._buttons()
                self._editor()

    def _examples(self) -> None:
        examples = self._finding.examples
        if not examples:
            return
        rows = {
            t("cards.row"): [e.row for e in examples],
            t("cards.value"): [e.value for e in examples],
        }
        if any(e.suggestion for e in examples):
            rows[t("cards.suggestion")] = [e.suggestion for e in examples]
        st.dataframe(rows, hide_index=True)

    def _proposal(self) -> None:
        option = self._finding.default_option
        if option:
            st.write(f"**{t('cards.proposal')}:** {fix_label(option)}")
            if option.loses:
                values = plain(", ".join(option.loses[:10]))
                st.warning(t("cards.loses", values=values))
            percent = round(self._finding.confidence * 100)
            st.caption(t("cards.confidence", percent=percent))
        elif self._finding.options:
            st.info(t("cards.question"))
        else:
            st.info(t("cards.no_proposal"))

    def _decided(self) -> None:
        decision = self._card.decision
        if decision is None:
            return
        st.success(t(f"cards.decided_{decision.action}"))
        if decision.from_rule:
            st.caption(t("cards.from_rule"))
            # A remembered rule is changed by deciding again about this table.
            self._buttons()
            self._editor()
        else:
            self.draw_undo()

    def draw_undo(self) -> None:
        """Button that forgets the decision. A remembered rule is forgotten in its screen."""
        decision = self._card.decision
        if decision is None or decision.from_rule:
            return
        if st.button(t("cards.undo"), key=f"undo_{self._key}") and _safely(
            lambda: self._client.undo(self._company, self._table, self._finding.id)
        ):
            st.rerun()

    def draw_change(self, table: str) -> None:
        """One line of the summary: what will change, and what will be lost."""
        decision = self._card.decision
        if decision is None:
            return
        option = chosen_option(self._card)
        fix = fix_label(option) if option else t("review.own_sql")
        st.write(
            "- "
            + t(
                "review.ready_line",
                table=plain(table),
                title=finding_text(self._finding, "title"),
                fix=fix,
                count=self._finding.affected_rows,
            )
        )
        if decision.from_rule:
            st.caption(t("cards.from_rule"))
        if option and option.loses:
            st.warning(t("cards.loses", values=plain(", ".join(option.loses[:10]))))

    def draw_question(self, table: str) -> None:
        """Ask about the finding: one button per answer, and the detail on demand."""
        finding = self._finding
        st.write(f"**{plain(table)}: {finding_text(finding, 'title')}**")
        st.write(finding_text(finding, "message"))
        st.caption(f"{t('cards.why')}: {finding_text(finding, 'why')}")
        for option in finding.options:
            if option.loses:
                st.warning(
                    f"{fix_label(option)}. "
                    + t("cards.loses", values=plain(", ".join(option.loses[:10])))
                )
        buttons = st.container(horizontal=True)
        for option in finding.options:
            kind = "primary" if option.is_default else "secondary"
            key = f"answer_{self._key}_{option.id}"
            if buttons.button(fix_label(option), key=key, type=kind):
                self._decide(DecisionRequest(action=Action.EDIT, option_id=option.id))
        if buttons.button(t("review.leave"), key=f"leave_{self._key}"):
            self._decide(DecisionRequest(action=Action.IGNORE))
        with st.expander(t("review.detail")):
            self._examples()
            self._editor()
            if any(option.reusable for option in finding.options):
                st.caption(t("review.remember_where"))

    def _decide(self, request: DecisionRequest) -> None:
        if _safely(
            lambda: self._client.decide(self._company, self._table, self._finding.id, request)
        ):
            st.rerun()

    def _show_preview(self, request: DecisionRequest) -> None:
        try:
            impact = self._client.preview_fix(self._company, self._table, self._finding.id, request)
        except ApiError as error:
            st.error(error_text(error))
            return
        st.info(
            t(
                "cards.preview_result",
                changed=impact.changed_rows,
                deleted=impact.deleted_rows,
                emptied=impact.emptied_cells,
            )
        )
        if impact.samples:
            st.dataframe(
                {
                    t("cards.row"): [s.row for s in impact.samples],
                    t("cards.column"): [s.column for s in impact.samples],
                    t("cards.before"): [s.before for s in impact.samples],
                    t("cards.after"): [s.after for s in impact.samples],
                },
                hide_index=True,
            )

    def _buttons(self) -> None:
        option = self._finding.default_option
        remember = False
        if option is None or option.reusable:
            remember = st.checkbox(t("cards.remember"), key=f"remember_{self._key}")
        accept, preview, ignore = st.columns(3)
        if option:
            if preview.button(t("cards.preview"), key=f"preview_{self._key}"):
                self._show_preview(DecisionRequest(action=Action.ACCEPT))
            if accept.button(t("cards.accept"), key=f"accept_{self._key}", type="primary"):
                self._decide(DecisionRequest(action=Action.ACCEPT, remember=remember))
        if ignore.button(t("cards.ignore"), key=f"ignore_{self._key}"):
            self._decide(DecisionRequest(action=Action.IGNORE, remember=remember))

    def _editor(self) -> None:
        finding = self._finding
        with st.popover(t("cards.edit")):
            request: DecisionRequest | None = None
            if finding.options:
                labels = [fix_label(option) for option in finding.options]
                index = st.radio(
                    t("cards.option"),
                    range(len(labels)),
                    format_func=lambda i: labels[i],
                    key=f"option_{self._key}",
                )
                chosen = finding.options[index or 0]
                request = DecisionRequest(action=Action.EDIT, option_id=chosen.id)
                if chosen.loses:
                    st.warning(t("cards.loses", values=plain(", ".join(chosen.loses[:10]))))
                original = ";\n".join(chosen.sql)
                editable = len(chosen.sql) == 1
            else:
                original, editable = "", True
            st.caption(t("cards.advanced"))
            sql = st.text_area(
                t("cards.advanced_help"),
                value=original,
                disabled=not editable,
                key=f"sql_{self._key}_{request.option_id if request else ''}",
            )
            if editable and sql.strip() and sql != original:
                request = DecisionRequest(action=Action.EDIT, sql=sql)
            if request is None:
                return
            if st.button(t("cards.preview"), key=f"preview_edit_{self._key}"):
                self._show_preview(request)
            if st.button(t("cards.apply_edit"), key=f"edit_{self._key}", type="primary"):
                self._decide(request)


def chosen_option(card: Card) -> FixOption | None:
    """Correction the user approved, or ``None`` if they wrote their own SQL."""
    decision, finding = card.decision, card.finding
    if decision is None or decision.sql is not None:
        return None
    if decision.option_id is None:
        return finding.default_option if decision.action is Action.ACCEPT else None
    return next((o for o in finding.options if o.id == decision.option_id), None)


def is_safe(card: Card) -> bool:
    """Recommended, without open questions and without leaving any cell empty."""
    option = card.finding.default_option
    return (
        card.decision is None
        and option is not None
        and not option.loses
        and not card.finding.needs_question
    )


def _draw_accept_safe(client: ApiClient, company: str, diagnosis: Diagnosis) -> None:
    safe = [card.finding for card in diagnosis.cards if is_safe(card)]
    if not safe:
        return
    label = t("cards.accept_safe", count=len(safe))
    if st.button(label, key=f"accept_safe_{diagnosis.table_id}", help=t("cards.accept_safe_help")):
        request = DecisionRequest(action=Action.ACCEPT)
        for finding in safe:
            if not _safely(
                lambda finding=finding: client.decide(
                    company, diagnosis.table_id, finding.id, request
                )
            ):
                return
        st.rerun()


def draw_cards(client: ApiClient, company: str, diagnosis: Diagnosis) -> None:
    """Draw every card, worst first, pending ones before decided ones."""
    st.subheader(t("cards.title"))
    if not diagnosis.cards:
        st.success(t("cards.none"))
        return
    pending = [card for card in diagnosis.cards if card.decision is None]
    decided = [card for card in diagnosis.cards if card.decision is not None]
    st.caption(t("cards.pending", pending=len(pending), total=len(diagnosis.cards)))
    _draw_accept_safe(client, company, diagnosis)
    for card in [*pending, *decided]:
        CardView(client, company, diagnosis.table_id, card).draw()
