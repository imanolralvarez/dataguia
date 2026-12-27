"""One question at a time, in the owner's words: what is asked, the row it is about and
one button per answer."""

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass

import streamlit as st

from assistant import MAX_QUESTION, ai_status
from dataguia.agent.models import ASK_USER, LEAVE, NO, YES, finding_key, relation_key
from dataguia.api.client import ApiClient, ApiError
from dataguia.modeling.decisions import Action, Card, DecisionRequest, Diagnosis
from dataguia.modeling.gold_models import RelationStatus
from dataguia.settings import Locale
from dataguia.validation import Finding, FindingCode, FixId
from relations import answer_relation
from texts import asked_text, column_name, error_text, plain, t, table_name

UPLOAD_DAY = "upload_day"
"""Answer to the stock question: use the day the file was uploaded."""
MAX_COLUMNS = 8
MAX_VALUES = 5
SURE_MATCH = 0.9
# A number or a date means little alone: these show the whole row.
_SHOWS_ROWS = frozenset(
    {
        FindingCode.COHERENCE_TOTAL,
        FindingCode.TOTAL_LARGER,
        FindingCode.TAX_IN_TOTAL,
        FindingCode.NUMBER_OUTLIER,
        FindingCode.NUMBER_NEGATIVE,
        FindingCode.NUMBER_ZERO,
        FindingCode.NEGATIVE_STOCK,
        FindingCode.DATE_FUTURE,
        FindingCode.DATE_TOO_OLD,
        FindingCode.REPEATED_ROWS,
    }
)
_HINTS = "review_hints"
_UNDERSTOOD = "_understood"
_REASONS = {FixId.RECOMPUTE_TOTAL.value: "suggested_total", LEAVE: "suggested_return"}


@dataclass(frozen=True)
class Question:
    """Something only the owner can answer."""

    key: str
    title: str
    why: str
    how: str
    choices: dict[str, str]
    """Answer -> what its button says."""
    decide: Callable[[str], None]
    show: Callable[[], None]
    """Draws what the question is about: rows, pairs of names or values."""
    where: str | None = None
    default: str | None = None
    has_hint: bool = False
    reads_text: bool = True
    """Whether it can be answered in the owner's own words."""


def _hint(client: ApiClient, company: str, key: str) -> str | None:
    """The answer the file itself suggests, asked to the API only once per question."""
    hints: dict[str, str | None] = st.session_state.setdefault(_HINTS, {})
    name = f"{company}_{key}"
    if name not in hints:
        try:
            choice = client.hint(company, key).choice
        except ApiError:
            # Only a help: without it the question is the same.
            return None
        hints[name] = None if choice == ASK_USER else choice
    return hints[name]


def draw_question(client: ApiClient, company: str, question: Question) -> bool:
    """Draw it. Says whether the owner doesn't know."""
    if question.where:
        st.caption(question.where)
    st.markdown(f"#### {question.title}")
    st.write(question.why)
    question.show()
    hint = _hint(client, company, question.key) if question.has_hint else None
    if hint in question.choices and hint in _REASONS:
        choice = question.choices[hint]
        st.markdown(f":material/lightbulb: {t('review.suggested', choice=choice)}")
        st.caption(t(f"review.{_REASONS[hint]}"))
    best = hint or question.default
    buttons = st.container(horizontal=True)
    for choice, label in question.choices.items():
        kind = "primary" if choice == best else "secondary"
        if buttons.button(label, key=f"answer_{question.key}_{choice}", type=kind):
            question.decide(choice)
    return buttons.button(t("review.unsure"), key=f"unsure_{question.key}", type="tertiary")


def draw_own_words(client: ApiClient, company: str, question: Question) -> None:
    """Answer by writing. The AI only says which button that is; the owner confirms it."""
    status = ai_status(client) if question.reads_text else None
    if not (status and status.ready):
        return
    with st.form(f"words_{question.key}", clear_on_submit=True, border=False):
        box, button = st.columns([4, 1], vertical_alignment="bottom")
        text = box.text_input(
            t("review.ask"), placeholder=t("review.ask_placeholder"), max_chars=MAX_QUESTION
        )
        sent = button.form_submit_button(t("review.ask_send"), width="stretch")
    if sent and text.strip():
        try:
            with st.spinner(t("review.ask_reading")):
                locale = Locale(st.session_state.locale)
                choice = client.reply(company, question.key, text.strip(), locale)
        except ApiError as error:
            st.error(error_text(error))
            return
        st.session_state[_UNDERSTOOD] = (question.key, choice)
    key, choice = st.session_state.get(_UNDERSTOOD, (None, ""))
    if key != question.key:
        return
    if choice not in question.choices:
        st.info(t("review.understood_unsure"))
        return
    row = st.container(horizontal=True, vertical_alignment="center")
    label = question.choices[choice]
    row.markdown(t("review.understood", choice=label), width="stretch")
    if row.button(t("review.understood_yes"), key=f"confirm_{question.key}", type="primary"):
        del st.session_state[_UNDERSTOOD]
        question.decide(choice)


# ---------------------------------------------------------------- about a problem


def _draw_rows(table: Diagnosis, finding: Finding) -> None:
    """The rows as the owner wrote them, with their own column names."""
    names = {c.technical: c.original or c.technical for c in table.column_names}
    rows = [example for example in finding.examples if example.cells]
    if not rows:
        return
    filled = [name for name in names if any(row.cells.get(name) for row in rows)]
    asked = set(finding.columns) if len(finding.columns) < len(names) else set()
    others = [name for name in filled if name not in asked]
    kept = asked | set(others[: max(MAX_COLUMNS - len(asked), 0)])
    shown = {t("cards.row"): [row.row for row in rows]}
    data = {names[c]: [row.cells.get(c) or "" for row in rows] for c in names if c in kept}
    # What the total would be, next to the one in the file.
    is_tax = finding.code is FindingCode.TAX_IN_TOTAL
    label = t("review.without_tax") if is_tax else t("review.expected")
    expected = {label: [row.suggestion for row in rows]}
    extra = expected if any(row.suggestion for row in rows) else {}
    st.dataframe({**shown, **data, **extra}, hide_index=True)


def _draw_values(finding: Finding) -> None:
    pairs = dict.fromkeys(
        (example.value.strip(), example.suggestion)
        for example in finding.examples
        if example.suggestion
    )
    if pairs:
        for value, suggestion in pairs:
            text = t("review.pair", value=plain(value), suggestion=plain(suggestion))
            st.markdown(f"- {text}")
        return
    values = list(dict.fromkeys(example.value.strip() for example in finding.examples))
    values = values or [value for option in finding.options for value in option.loses]
    if values:
        st.write(t("review.for_example", values=plain(", ".join(values[:MAX_VALUES]))))


def _draw_finding(table: Diagnosis, finding: Finding) -> None:
    if finding.code in _SHOWS_ROWS:
        _draw_rows(table, finding)
        return
    _draw_values(finding)
    for option in finding.options:
        # "Leave it empty" says it all; the others could surprise.
        if option.loses and option.id is not FixId.CLEAR:
            values = plain(", ".join(option.loses[:MAX_VALUES]))
            label = asked_text(finding, option.id.value)
            st.caption(t("review.erases", option=label, values=values))


def about_finding(client: ApiClient, company: str, table: Diagnosis, card: Card) -> Question:
    """The question about a problem found in a table."""
    finding = card.finding

    def decide(choice: str) -> None:
        request = (
            DecisionRequest(action=Action.IGNORE)
            if choice == LEAVE
            else DecisionRequest(action=Action.EDIT, option_id=FixId(choice))
        )
        try:
            client.decide(company, table.table_id, finding.id, request)
        except ApiError as error:
            st.error(error_text(error))
        else:
            st.rerun()

    choices = {option.id.value: asked_text(finding, option.id.value) for option in finding.options}
    default = finding.default_option
    return Question(
        key=finding_key(table.table_id, finding.id),
        title=asked_text(finding, "question"),
        why=asked_text(finding, "why"),
        how=asked_text(finding, "how"),
        choices={**choices, LEAVE: asked_text(finding, "keep")},
        decide=decide,
        show=lambda: _draw_finding(table, finding),
        where=t("review.in_table", table=table_name(table.table_name)),
        default=default.id.value if default else None,
        has_hint=finding.code in (FindingCode.COHERENCE_TOTAL, FindingCode.NUMBER_NEGATIVE),
    )


# ---------------------------------------------------------------- about a connection


def about_relation(client: ApiClient, company: str, item: RelationStatus) -> Question:
    """Whether two tables talk about the same thing."""
    link = item.relation

    def show() -> None:
        if link.zeros_differ:
            st.caption(t("model.zeros"))

    return Question(
        key=relation_key(link),
        title=t(
            "review.relation_question",
            left_column=column_name(link.left_table, link.left_column),
            left=table_name(link.left_table),
            right_column=column_name(link.right_table, link.right_column),
            right=table_name(link.right_table),
        ),
        why=t("review.relation_why", percent=f"{link.match_ratio:.0%}"),
        how=t("review.relation_how"),
        choices={YES: t("review.relation_yes"), NO: t("review.relation_no")},
        decide=lambda choice: answer_relation(client, company, item, accepted=choice == YES),
        show=show,
        # Almost every value matches: most likely they are the same.
        default=YES if link.match_ratio >= SURE_MATCH else None,
    )


# ---------------------------------------------------------------- about the stock


def about_stock(key: str, answer: Callable[[dt.date | str], None]) -> Question:
    """What day the inventory was counted."""

    def show() -> None:
        day = st.date_input(t("review.pick_day"), value=None, key="stock_date", format="DD/MM/YYYY")
        if isinstance(day, dt.date):
            answer(day)

    return Question(
        key=key,
        title=t("review.stock_day"),
        why=t("review.stock_day_help"),
        how=t("review.stock_day_help"),
        choices={UPLOAD_DAY: t("review.upload_day")},
        decide=answer,
        show=show,
        default=UPLOAD_DAY,
        reads_text=False,
    )
