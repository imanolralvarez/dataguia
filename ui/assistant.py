"""Talk to the app: ask about the business in plain words and get the real numbers."""

import datetime as dt
import time

import streamlit as st

from charts import money
from dataguia.agent.chat_models import ChatAnswer, ChatRequest, Group, Measure, Period, Sentence
from dataguia.agent.chat_models import Topic as Ask
from dataguia.api.ai import AIStatus
from dataguia.api.client import ApiClient, ApiError
from dataguia.settings import get_settings
from texts import error_text, month_name, plain, provider_name, t

MAX_QUESTION = 300
RETRY_SECONDS = 60
"""A model that is off is asked again after this, not on every click."""
MAX_SHOWN = 20
"""Questions kept on screen."""
_MONEY = frozenset({"amount", "amount_before", "low", "high"})
_MONTHS = frozenset({"month", "before"})
_DAYS = frozenset({"start", "end"})

# What an owner asks first. They work without AI: each one is already a form.
SUGGESTIONS: dict[str, ChatRequest] = {
    "advice": ChatRequest(topic=Ask.ADVICE),
    "last_month": ChatRequest(topic=Ask.SALES, period=Period.LAST_MONTH),
    "top": ChatRequest(topic=Ask.SALES, group=Group.PRODUCT),
    "change": ChatRequest(topic=Ask.CHANGE),
    "order": ChatRequest(topic=Ask.ORDER),
    "profit": ChatRequest(topic=Ask.SALES, group=Group.PRODUCT, measure=Measure.PROFIT),
    "weekday": ChatRequest(topic=Ask.SALES, group=Group.WEEKDAY),
    "idle": ChatRequest(topic=Ask.IDLE),
}

Talk = list[tuple[str, ChatAnswer]]


# ---------------------------------------------------------------- an answer in words


def _value(value: object, measure: Measure) -> str:
    number = float(str(value))
    if measure in (Measure.MONEY, Measure.PROFIT):
        return plain(money(number))
    return t(f"chat.values.{measure.value}", value=plain(f"{number:,.10g}"))


def _label(label: str, group: Group) -> str:
    """A label as people read it. The ones from the files come as they are written."""
    if group is Group.MONTH:
        return month_name(label)
    if group is Group.WEEKDAY:
        return t(f"weekdays.{int(float(label))}")
    return _day(label) if group is Group.DAY else label


def _day(text: str) -> str:
    return dt.date.fromisoformat(text).strftime("%d/%m/%Y")


def sentence_text(
    sentence: Sentence, measure: Measure = Measure.MONEY, group: Group = Group.NONE
) -> str:
    """One sentence, with its values formatted and everything from the files escaped."""
    shown: dict[str, object] = {}
    for name, value in sentence.params.items():
        if name == "value":
            shown[name] = _value(value, measure)
        elif name in _MONEY:
            shown[name] = plain(money(float(str(value))))
        elif name in _MONTHS:
            shown[name] = month_name(str(value))
        elif name in _DAYS:
            shown[name] = _day(str(value))
        elif name == "units":
            shown[name] = plain(f"{float(str(value)):,.10g}")
        elif name == "label":
            shown[name] = plain(_label(str(value), group))
        else:
            # Counts stay as numbers: the texts choose singular or plural with them.
            shown[name] = value if isinstance(value, int) else plain(value)
    return t(sentence.key, **shown)


def draw_answer(answer: ChatAnswer) -> None:
    """The sentences, the list and where it comes from."""
    texts = [sentence_text(item, answer.measure, answer.group) for item in answer.sentences]
    if answer.request.topic is Ask.ADVICE and len(texts) > 1:
        st.markdown("\n".join(f"{number}. {text}" for number, text in enumerate(texts, 1)))
    else:
        for text in texts:
            st.markdown(text)
    if answer.lines:
        is_money = answer.measure in (Measure.MONEY, Measure.PROFIT)
        st.dataframe(
            {
                t(f"chat.groups.{answer.group.value}"): [
                    _label(line.label, answer.group) for line in answer.lines
                ],
                t(f"chat.measures.{answer.measure.value}"): [
                    money(line.value) if is_money else f"{line.value:,.10g}"
                    for line in answer.lines
                ],
            },
            hide_index=True,
        )
    if answer.notes:
        st.caption(" ".join(sentence_text(note) for note in answer.notes))


# ---------------------------------------------------------------- the conversation


def _talk(company: str) -> Talk:
    talks: dict[str, Talk] = st.session_state.setdefault("_talks", {})
    return talks.setdefault(company, [])


def ai_status(client: ApiClient) -> AIStatus | None:
    """Whether questions can be written. ``None`` in the public demo, which has no AI."""
    if get_settings().demo.enabled:
        return None
    asked, status = st.session_state.get("_ai_status", (0.0, None))
    if status is None or (not status.ready and time.monotonic() - asked > RETRY_SECONDS):
        status = client.ai_status()
        st.session_state["_ai_status"] = (time.monotonic(), status)
    kept: AIStatus = status
    return kept


def _ask(client: ApiClient, company: str, question: str, request: ChatRequest | None) -> None:
    talk = _talk(company)
    previous = talk[-1][1].request if talk else None
    try:
        with st.spinner(t("chat.thinking")):
            if request:
                answer = client.chat_request(company, request)
            else:
                answer = client.chat(company, question, previous)
    except ApiError as error:
        st.error(error_text(error))
        return
    talk.append((question, answer))
    del talk[:-MAX_SHOWN]
    st.rerun()


def draw_chat(client: ApiClient, company: str) -> None:
    """The conversation, what can be asked and the box to write in."""
    status = ai_status(client)
    talk = _talk(company)
    for question, answer in talk:
        with st.chat_message("user"):
            st.markdown(plain(question))
        with st.chat_message("assistant", avatar=":material/storefront:"):
            draw_answer(answer)
    asked: tuple[str, ChatRequest | None] | None = None
    if status and status.ready:
        # Inside a form, so the box is part of the page and not stuck to the bottom.
        with st.form("ask", clear_on_submit=True, border=False):
            box, button = st.columns([5, 1], vertical_alignment="bottom")
            text = box.text_input(
                t("chat.lead"), placeholder=t("chat.placeholder"), max_chars=MAX_QUESTION
            )
            sent = button.form_submit_button(t("review.ask_send"), type="primary", width="stretch")
        if sent and len(text.strip()) > 1:
            asked = text.strip(), None
        st.caption(t("chat.try"))
    else:
        st.caption(t("chat.no_ai_demo" if get_settings().demo.enabled else "chat.no_ai"))
    chips = st.container(horizontal=True)
    for name, request in SUGGESTIONS.items():
        label = t(f"chat.suggest.{name}")
        if chips.button(label, key=f"suggest_{name}"):
            asked = label, request
    if asked:
        _ask(client, company, *asked)
    if status and status.ready:
        key = "chat.private" if status.local else "chat.private_remote"
        st.caption(f":material/lock: {t(key, provider=provider_name(status.provider))}")
    if talk and st.button(t("chat.clear"), key="clear_chat", type="tertiary"):
        talk.clear()
        st.rerun()


def draw_ask(client: ApiClient, company: str) -> None:
    """The whole screen."""
    st.title(t("chat.title"))
    st.write(t("chat.lead"))
    draw_chat(client, company)
