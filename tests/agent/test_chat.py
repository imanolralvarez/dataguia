"""The chat: the model only fills a form, the code answers with the company's own numbers."""

import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest

from dataguia.agent.chat_data import find_products, months_to_compare, period_days
from dataguia.agent.chat_models import (
    ChatAnswer,
    ChatRequest,
    Group,
    HelpTopic,
    Measure,
    Period,
    Sort,
    Term,
    Topic,
)
from dataguia.agent.models import ASK_USER, finding_key
from dataguia.container import Container
from dataguia.i18n import get_translator, placeholders
from dataguia.llm import Completion, LLMError, LLMErrorCode, Message
from dataguia.modeling.decisions import Action
from dataguia.settings import Locale, Settings
from dataguia.storage.metadata import NotFoundError

SALES = """Fecha,Factura,Código,Producto,Cantidad,Total,Cliente
01/10/2025,F1,A1,Arroz 5 lb,2,10.00,Ana
02/10/2025,F2,A2,Leche 1 L,1,2.00,Beto
15/10/2025,F3,A3,Pan de molde,4,8.00,Ana
20/10/2025,F3,A1,Arroz 5 lb,1,5.00,Ana
31/10/2025,F4,A4,Arroz 1 lb,3,3.00,Beto
01/11/2025,F5,A1,Arroz 5 lb,1,5.00,Ana
12/11/2025,F6,A2,Leche 1 L,6,12.00,Ana
30/11/2025,F7,A3,Pan de molde,1,2.00,Beto
"""
STOCK = """Código,Producto,Existencia,Costo
A1,Arroz 5 lb,10,3.00
A2,Leche 1 L,0,1.50
A3,Pan de molde,5,1.00
A4,Arroz 1 lb,2,0.50
A5,Escoba,4,2.50
"""
TODAY = dt.date(2025, 12, 16)


class Reader:
    """Answers what the test says, and remembers what it was asked."""

    name = "fake"
    model = "test"
    is_local = True

    def __init__(self, *answers: dict[str, Any] | LLMError) -> None:
        self.answers = list(answers)
        self.asked: list[list[Message]] = []

    def complete(self, messages: list[Message], schema: dict[str, Any]) -> Completion:
        self.asked.append(list(messages))
        answer = self.answers.pop(0)
        if isinstance(answer, LLMError):
            raise answer
        return Completion(text=json.dumps(answer), model=self.model)

    def check(self) -> LLMErrorCode | None:
        return None


def _container(
    tmp_path: Path,
    model: Reader | None = None,
    files: dict[str, str] | None = None,
    monkeypatch: pytest.MonkeyPatch | None = None,
) -> Container:
    container = Container(Settings(data_dir=tmp_path), llm=model)
    if monkeypatch:
        monkeypatch.setattr(type(container.cleaning), "today", lambda _: TODAY)
    for name, text in (files or {}).items():
        container.uploads.load("acme", "ana", name, text.encode())
    if files:
        token = container.review.review("acme").token
        container.review.apply("acme", "ana", TODAY, token, accept_safe=True)
    return container


@pytest.fixture
def shop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Container:
    files = {"ventas.csv": SALES, "inventario.csv": STOCK}
    return _container(tmp_path, files=files, monkeypatch=monkeypatch)


def _answer(container: Container, topic: Topic, **form: Any) -> ChatAnswer:
    return container.chat.answer("acme", "ana", ChatRequest(topic=topic, **form))


def _value(answer: ChatAnswer, sentence: int = 0) -> object:
    params = answer.sentences[sentence].params
    return params.get("value", params.get("amount"))


def _keys(answer: ChatAnswer) -> list[str]:
    return [sentence.key for sentence in answer.sentences]


# ---------------------------------------------------------------- numbers


def test_the_total_is_the_one_of_the_cards(shop: Container) -> None:
    build = shop.gold.status("acme").current
    assert build
    net = next(m.value for m in build.metrics if m.id == "net_sales")
    assert _value(_answer(shop, Topic.SALES)) == net == 47


@pytest.mark.parametrize(
    ("form", "expected"),
    [
        ({"period": Period.LAST_MONTH}, 19),
        ({"period": Period.ONE_MONTH, "month": 10}, 28),
        ({"period": Period.LAST_7_DAYS}, 2),
        ({"period": Period.LAST_30_DAYS}, 19),
        ({"period": Period.THIS_YEAR, "measure": Measure.UNITS}, 19),
        ({"measure": Measure.INVOICES}, 7),
        ({"product": "leches"}, 14),
        ({"product": "ARROZ", "measure": Measure.UNITS}, 7),
        ({"product": "pan", "period": Period.LAST_MONTH}, 2),
        ({"measure": Measure.PROFIT, "product": "leche"}, 3.5),
    ],
)
def test_a_total_of_some_days_and_products(
    shop: Container, form: dict[str, Any], expected: float
) -> None:
    assert _value(_answer(shop, Topic.SALES, **form)) == expected


def test_best_and_worst(shop: Container) -> None:
    best = _answer(shop, Topic.SALES, group=Group.PRODUCT)
    assert [line.label for line in best.lines] == [
        "Arroz 5 lb",
        "Leche 1 L",
        "Pan de molde",
        "Arroz 1 lb",
    ]
    assert best.sentences[1].params["label"] == "Arroz 5 lb"
    worst = _answer(shop, Topic.SALES, group=Group.PRODUCT, sort=Sort.WORST)
    assert worst.sentences[1].key == "chat.last.product"
    assert worst.sentences[1].params["label"] == "Arroz 1 lb"


def test_months_stay_in_order_and_weekdays_are_an_average(shop: Container) -> None:
    months = _answer(shop, Topic.SALES, group=Group.MONTH)
    assert [line.label for line in months.lines] == ["2025-10", "2025-11"]
    assert months.sentences[1].params["label"] == "2025-10"
    # Two Wednesdays: 10 + 8 on the 1st and the 15th of October, and 12 in November.
    weekdays = _answer(shop, Topic.SALES, group=Group.WEEKDAY)
    assert {line.label: line.value for line in weekdays.lines}["3"] == 10
    assert "chat.weekday_note" in [note.key for note in weekdays.notes]


def test_why_sales_changed_says_which_products(shop: Container) -> None:
    answer = _answer(shop, Topic.CHANGE)
    assert answer.sentences[0].key == "chat.change.down"
    assert answer.sentences[0].params["percent"] == 32
    changed = {line.label: line.value for line in answer.lines}
    assert changed == {"Arroz 5 lb": -10, "Pan de molde": -6, "Arroz 1 lb": -3, "Leche 1 L": 10}
    assert sum(changed.values()) == 19 - 28


def test_stock_orders_and_what_does_not_sell(shop: Container) -> None:
    rice = _answer(shop, Topic.STOCK, product="arroz")
    assert _value(rice) == 12
    assert {line.label for line in rice.lines} == {"Arroz 5 lb", "Arroz 1 lb"}
    order = _answer(shop, Topic.ORDER)
    assert [(line.label, line.value) for line in order.lines] == [("Leche 1 L", 3)]
    assert _keys(_answer(shop, Topic.ORDER, product="arroz")) == ["chat.not_needed"]
    idle = _answer(shop, Topic.IDLE)
    assert {line.label for line in idle.lines} == {"Escoba", "Arroz 1 lb"}
    assert _value(idle) == 11


def test_a_product_nobody_counted_is_not_called_enough(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {"ventas.csv": SALES, "inventario.csv": STOCK.replace("molde,5,", "molde,,")}
    shop = _container(tmp_path, files=files, monkeypatch=monkeypatch)
    for topic in (Topic.STOCK, Topic.ORDER):
        assert _keys(_answer(shop, topic, product="pan")) == ["chat.no_stock"]


def test_the_customer_list_works_without_a_customer_file(shop: Container) -> None:
    answer = _answer(shop, Topic.SALES, group=Group.CUSTOMER)
    assert [(line.label, line.value) for line in answer.lines] == [("Ana", 40), ("Beto", 7)]


# ---------------------------------------------------------------- honest when it can't


@pytest.mark.parametrize(
    ("form", "key"),
    [
        ({"topic": Topic.SALES, "product": "cerveza"}, "chat.no_product"),
        ({"topic": Topic.SALES, "period": Period.TODAY}, "chat.nothing_then"),
        ({"topic": Topic.SALES, "group": Group.SELLER}, "chat.missing.seller"),
        ({"topic": Topic.SALES, "group": Group.CATEGORY}, "chat.missing.category"),
        ({"topic": Topic.EXPENSES}, "chat.missing.expenses"),
        ({"topic": Topic.FORECAST}, "chat.no_forecast"),
        ({"topic": Topic.OTHER}, "chat.other"),
        ({"topic": Topic.HELP}, "chat.other"),
        ({"topic": Topic.HELP, "help": HelpTopic.UNDO}, "chat.help.undo"),
        ({"topic": Topic.MEANING, "term": Term.GROSS_MARGIN}, "metrics.gross_margin.help"),
    ],
)
def test_it_says_what_is_missing(shop: Container, form: dict[str, Any], key: str) -> None:
    assert _keys(shop.chat.answer("acme", "ana", ChatRequest(**form))) == [key]


def test_without_numbers_it_says_so(tmp_path: Path) -> None:
    assert _keys(_answer(_container(tmp_path), Topic.SALES)) == ["chat.no_numbers"]


def test_sales_without_the_rest_of_the_columns(tmp_path: Path) -> None:
    container = _container(
        tmp_path, files={"ventas.csv": "Factura,Código,Total\nF1,A1,5\nF2,A2,6\n"}
    )
    assert _value(_answer(container, Topic.SALES)) == 11
    for form in ({"period": Period.LAST_MONTH}, {"group": Group.MONTH}):
        assert _keys(_answer(container, Topic.SALES, **form)) == ["chat.missing.date"]
    for topic in (Topic.CHANGE, Topic.STOCK, Topic.ORDER, Topic.IDLE, Topic.ADVICE):
        assert _answer(container, topic).sentences


def test_expenses_by_kind(tmp_path: Path) -> None:
    text = "Fecha,Gasto,Monto\n01/11/2025,Luz,40\n25/11/2025,Alquiler,200\n09/11/2025,Luz,10\n"
    container = _container(tmp_path, files={"gastos.csv": text})
    answer = _answer(container, Topic.EXPENSES)
    assert _value(answer) == 250
    assert [(line.label, line.value) for line in answer.lines] == [("Alquiler", 200), ("Luz", 50)]


# ---------------------------------------------------------------- days and names


def test_days_of_each_period() -> None:
    known = (dt.date(2024, 3, 5), dt.date(2025, 2, 10))
    today = dt.date(2025, 3, 1)

    def days(**form: Any) -> object:
        return period_days(ChatRequest(topic=Topic.SALES, **form), known, today)

    assert days() is None
    assert days(period=Period.YESTERDAY) == (dt.date(2025, 2, 28), dt.date(2025, 2, 28))
    assert days(period=Period.LAST_MONTH) == (dt.date(2025, 2, 1), dt.date(2025, 2, 28))
    assert days(period=Period.LAST_7_DAYS) == (dt.date(2025, 2, 4), dt.date(2025, 2, 10))
    december = days(period=Period.ONE_MONTH, month=12)
    assert december == (dt.date(2024, 12, 1), dt.date(2024, 12, 31))


def test_an_unfinished_month_is_compared_by_the_same_days() -> None:
    known = (dt.date(2025, 1, 1), dt.date(2025, 3, 30))
    before, last = months_to_compare(known, dt.date(2025, 3, 31)) or (None, None)
    assert before == (dt.date(2025, 2, 1), dt.date(2025, 2, 28))
    assert last == (dt.date(2025, 3, 1), dt.date(2025, 3, 30))
    # Once the month is over, it counts whole.
    before, last = months_to_compare(known, dt.date(2025, 4, 9)) or (None, None)
    assert last == (dt.date(2025, 3, 1), dt.date(2025, 3, 31))
    assert months_to_compare((dt.date(2025, 3, 2), known[1]), dt.date(2025, 4, 9)) is None


def test_products_are_found_by_whole_words_first() -> None:
    names = {"1": "Pan de molde", "2": "Panela", "3": "Café Durán 8 oz", "4": "Pañales talla M"}
    assert find_products("panes", names) == ["1"]
    assert find_products("cafe duran", names) == ["3"]
    assert find_products("pañal", names) == ["4"]
    assert find_products("panel", names) == ["2"]
    assert find_products("de la", names) == []


# ---------------------------------------------------------------- the model


def _form(**values: Any) -> dict[str, Any]:
    return ChatRequest(**values).model_dump(mode="json")


def test_the_model_reads_the_question_and_never_the_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = Reader(_form(topic=Topic.SALES, product="arroz", period=Period.LAST_MONTH))
    container = _container(tmp_path, model, {"v.csv": SALES}, monkeypatch)
    answer = container.chat.ask("acme", "ana", "¿cuánto arroz vendí el mes pasado?")
    assert _value(answer) == 5
    sent = " ".join(message.content for message in model.asked[0])
    assert "mes pasado" in sent
    assert not any(word in sent for word in ("Ana", "Beto", "5 lb", "F1", "Código"))


def test_a_translated_product_is_asked_again(tmp_path: Path) -> None:
    model = Reader(
        _form(topic=Topic.SALES, product="rice"), _form(topic=Topic.SALES, product="arroz")
    )
    container = _container(tmp_path, model, {"v.csv": SALES})
    assert _value(container.chat.ask("acme", "ana", "ventas de arroz")) == 23
    assert len(model.asked) == 2


def test_the_conversation_goes_on(tmp_path: Path) -> None:
    model = Reader(_form(topic=Topic.SALES, product="arroz", period="one_month", month=10))
    container = _container(tmp_path, model, {"v.csv": SALES})
    previous = ChatRequest(topic=Topic.SALES, product="arroz")
    # The product isn't in this question, but it was in the one before.
    assert _value(container.chat.ask("acme", "ana", "¿y en octubre?", previous)) == 18
    assert '"previous"' in model.asked[0][1].content


def test_a_question_it_does_not_understand_gets_an_honest_answer(tmp_path: Path) -> None:
    bad = {"topic": "sales", "product": "'; DROP TABLE x; --"}
    attempts = Settings().llm.max_attempts
    container = _container(tmp_path, Reader(*[bad] * attempts), {"v.csv": SALES})
    assert _keys(container.chat.ask("acme", "ana", "bla bla")) == ["chat.other"]
    assert "chat_failed" in [entry.action for entry in container.audit.list("acme")]


def test_a_product_with_sql_is_only_a_name(shop: Container) -> None:
    evil = "x'); DROP TABLE fact_sales; --"
    assert _keys(_answer(shop, Topic.SALES, product=evil)) == ["chat.no_product"]
    assert _value(_answer(shop, Topic.SALES)) == 47


def test_without_ai_a_written_question_says_it_is_off(shop: Container) -> None:
    with pytest.raises(LLMError) as error:
        shop.chat.ask("acme", "ana", "¿cuánto vendí?")
    assert error.value.code is LLMErrorCode.DISABLED


def test_every_answer_is_in_the_log_with_its_sql(shop: Container) -> None:
    answer = _answer(shop, Topic.SALES, product="arroz")
    entry = shop.audit.list("acme")[-1]
    assert entry.action == "chat_answered"
    assert entry.sql
    assert all(query in entry.sql for query in answer.sql)
    assert "fact_sales" in entry.sql


# ---------------------------------------------------------------- "Revisa" in their own words


def _pending(container: Container) -> str:
    table = container.review.review("acme").tables[0]
    card = next(c for c in table.cards if c.finding.code.value == "coherence_total")
    return finding_key(table.table_id, card.finding.id)


def test_an_answer_in_their_words_decides_nothing(tmp_path: Path, fixtures_dir: Path) -> None:
    model = Reader({"choice": "recompute_total"}, {"choice": "delete_everything"})
    model.answers += [LLMError(LLMErrorCode.INVALID_ANSWER)]
    container = _container(tmp_path, model)
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    container.uploads.load("acme", "ana", "a.xlsx", content)
    key = _pending(container)
    asked, answers = container.agent.wording("acme", key, Locale.ES)
    assert {"recompute_total", "leave"} <= set(answers)

    def read(text: str) -> str:
        return container.chat.read_reply("acme", "ana", asked, answers, text).choice

    assert read("el total está malo") == "recompute_total"
    # An answer that is not a button is never accepted.
    assert read("borra todo") in ("explain", ASK_USER)
    cards = container.review.review("acme").tables[0].cards
    assert not any(card.decision and card.decision.action is Action.EDIT for card in cards)
    sent = " ".join(message.content for message in model.asked[0])
    assert "Jabón" not in sent
    with pytest.raises(NotFoundError):
        container.agent.wording("acme", "no-existe", Locale.ES)


# ---------------------------------------------------------------- texts


def test_every_text_of_the_chat_gets_its_values(shop: Container) -> None:
    """Whatever it says, the text exists and the answer brings every value it needs."""
    catalog = get_translator().catalogs[Locale.ES]
    forms = [{"topic": topic} for topic in Topic]
    forms += [{"topic": Topic.SALES, "group": g, "sort": s} for g in Group for s in Sort]
    forms += [{"topic": Topic.SALES, "measure": m, "product": "pan"} for m in Measure]
    forms += [{"topic": Topic.STOCK, "product": "pan"}, {"topic": Topic.ORDER, "product": "x"}]
    forms += [{"topic": Topic.HELP, "help": item} for item in HelpTopic]
    forms += [{"topic": Topic.MEANING, "term": item} for item in Term]
    forms += [{"topic": Topic.SALES, "period": p, "month": 10} for p in Period]
    for form in forms:
        answer = shop.chat.answer("acme", "ana", ChatRequest(**form))
        for sentence in (*answer.sentences, *answer.notes):
            assert placeholders(catalog[sentence.key]) <= set(sentence.params), sentence.key
