"""The chat: the model understands the question; the code looks for the answer.

The model never sees the data and writes nothing that is shown. It fills a form with
choices from closed lists. The code checks it, builds the query, passes it through the SQL
Guard and answers with fixed texts. Without AI, the suggestion buttons send the same form.
"""

import datetime as dt
from collections.abc import Callable

from sqlalchemy.orm import Session, sessionmaker

from dataguia.agent import chat_prompts as prompts
from dataguia.agent import chat_sql as sql
from dataguia.agent.chat_data import ChatData, Days, find_products, months_to_compare, period_days
from dataguia.agent.chat_models import (
    ChatAnswer,
    ChatRequest,
    Group,
    HelpTopic,
    Line,
    Measure,
    Period,
    ReadAnswer,
    Sentence,
    Sort,
    Term,
    Topic,
)
from dataguia.analytics.forecast import forecast
from dataguia.audit.log import AuditLog
from dataguia.bi.brief import recommendations
from dataguia.llm import LLMConfig, LLMError, LLMErrorCode, LLMProvider, ask_structured
from dataguia.llm.metering import CallLedger
from dataguia.modeling.gold import GoldService
from dataguia.sql_guard import SqlGuard
from dataguia.storage.workspace import Workspace

MAX_MOVERS = 3
MAX_PRODUCTS = 10_000
SAME = 0.01
"""A change smaller than this is "about the same"."""
# The column that is missing -> the text that says what to upload.
_MISSING = {
    "fact_sales.date": "date",
    "fact_sales.quantity": "quantity",
    "fact_sales.invoice": "invoice",
    "fact_sales.product_key": "product",
    "fact_sales.customer_key": "customer",
    "fact_sales.seller_key": "seller",
    "fact_sales.branch_key": "branch",
    "dim_product.category": "category",
    "dim_product.cost": "cost",
}


def _say(key: str, **params: str | int | float) -> Sentence:
    return Sentence(key=f"chat.{key}", params=params)


def _counted(days: Days) -> Sentence:
    first, last = days
    if first == last:
        return _say("one_day", start=first.isoformat())
    return _say("days", start=first.isoformat(), end=last.isoformat())


def _only(request: ChatRequest, *sentences: Sentence) -> ChatAnswer:
    return ChatAnswer(request=request, sentences=list(sentences))


def understand(
    provider: LLMProvider, question: str, previous: ChatRequest | None, max_attempts: int
) -> ChatRequest:
    """Turn a question into a form. Raises ``LLMError`` if it doesn't manage to."""
    return ask_structured(
        provider,
        prompts.read_messages(question, previous),
        ChatRequest,
        max_attempts,
        prompts.read_check(question, previous),
        prompts.read_schema(),
    ).value


class ChatService:
    """Answers questions about the numbers of a company."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        audit: AuditLog,
        gold: GoldService,
        workspace: Callable[[str], Workspace],
        guard: SqlGuard,
        provider: LLMProvider | None,
        ledger: CallLedger,
        llm_config: LLMConfig,
        timeout_seconds: float,
        today: Callable[[], dt.date],
    ) -> None:
        self._sessions = sessions
        self._audit = audit
        self._gold = gold
        self._workspace = workspace
        self._guard = guard
        self._provider = provider
        self._ledger = ledger
        self._llm_config = llm_config
        self._timeout = timeout_seconds
        self._today = today

    # ------------------------------------------------------------ with AI

    def ask(
        self, company_id: str, user: str, question: str, previous: ChatRequest | None = None
    ) -> ChatAnswer:
        """Understand a question and answer it."""
        provider = self._ready(company_id, user)
        try:
            request = understand(provider, question, previous, self._llm_config.max_attempts)
        except LLMError as exc:
            self._record(company_id, user, "chat_failed", error=exc.code.value)
            if exc.code is not LLMErrorCode.INVALID_ANSWER:
                raise
            # It didn't understand: say what can be asked instead of showing an error.
            request = ChatRequest(topic=Topic.OTHER)
        return self.answer(company_id, user, request, model=provider.model)

    def read_reply(
        self, company_id: str, user: str, asked: str, answers: dict[str, str], text: str
    ) -> ReadAnswer:
        """Which button of a question of "Revisa" the person means. Decides nothing."""
        provider = self._ready(company_id, user)
        try:
            choice = ask_structured(
                provider,
                prompts.reply_messages(asked, answers, text),
                prompts.Reply,
                self._llm_config.max_attempts,
                prompts.reply_check(answers),
                prompts.reply_schema(answers),
            ).value.choice
        except LLMError as exc:
            self._record(company_id, user, "chat_failed", error=exc.code.value)
            if exc.code is not LLMErrorCode.INVALID_ANSWER:
                raise
            choice = prompts.EXPLAIN
        self._record(company_id, user, "chat_read", model=provider.model, choice=choice)
        return ReadAnswer(choice=choice)

    def _ready(self, company_id: str, user: str) -> LLMProvider:
        if self._provider is None:
            raise LLMError(LLMErrorCode.DISABLED)
        return self._ledger.meter(self._provider, company_id, user)

    # ------------------------------------------------------------ without AI

    def answer(
        self, company_id: str, user: str, request: ChatRequest, model: str | None = None
    ) -> ChatAnswer:
        """Answer a question that is already a form."""
        answer = self._answer(company_id, request)
        self._record(
            company_id,
            user,
            "chat_answered",
            sql=";\n".join(answer.sql) or None,
            model=model,
            topic=request.topic.value,
            product=request.product,
        )
        return answer

    def _answer(self, company_id: str, request: ChatRequest) -> ChatAnswer:
        if request.topic is Topic.HELP and request.help is not HelpTopic.NONE:
            return _only(request, _say(f"help.{request.help.value}"))
        if request.topic is Topic.MEANING and request.term is not Term.NONE:
            if request.term is Term.ABC:
                return _only(request, Sentence(key="orders.abc_help"))
            return _only(request, Sentence(key=f"metrics.{request.term.value}.help"))
        answers: dict[Topic, Callable[[ChatData, ChatRequest], ChatAnswer]] = {
            Topic.SALES: self._sales,
            Topic.CHANGE: self._change,
            Topic.STOCK: self._stock,
            Topic.ORDER: self._order,
            Topic.IDLE: self._idle,
            Topic.FORECAST: self._forecast,
            Topic.ADVICE: self._advice,
            Topic.EXPENSES: self._expenses,
        }
        if request.topic not in answers:
            return _only(request, _say("other"))
        build = self._gold.status(company_id).current
        if build is None:
            return _only(request, _say("no_numbers"))
        with self._workspace(company_id).connect() as con:
            data = ChatData(con, build, self._guard, self._timeout, self._today())
            answer = answers[request.topic](data, request)
        return answer.model_copy(update={"sql": data.ran})

    # ------------------------------------------------------------ sales

    def _sales(self, data: ChatData, request: ChatRequest) -> ChatAnswer:
        group, measure = request.group, request.measure
        if "fact_sales.total" not in data.columns:
            return _only(request, _say("missing.sales"))
        for column in sql.needed_columns(group, measure):
            if column not in data.columns:
                return _only(request, _say(f"missing.{_MISSING[column]}"))
        known = data.days("fact_sales")
        if known is None and request.period is not Period.ALL:
            return _only(request, _say("missing.date"))
        products: list[str] | None = None
        notes: list[Sentence] = []
        if request.product:
            products = data.products(request.product)
            if not products:
                return _only(request, _say("no_product", product=request.product))
            notes.append(_say("searched", product=request.product, count=len(products)))
            if len(products) > 1 and group is Group.NONE:
                group = Group.PRODUCT
        days = period_days(request, known, data.today) if known else None
        total = data.number(sql.sales_sql(Group.NONE, measure, days, products, data.columns))
        if not total:
            return self._nothing(request, days, known)
        if counted := days or known:
            notes.append(_counted(counted))
        if measure is Measure.PROFIT:
            notes.append(_say("profit_note"))
        key = "total_product" if products else "total"
        answer = ChatAnswer(
            request=request,
            sentences=[_say(f"{key}.{measure.value}", value=total, product=request.product)],
            measure=measure,
            group=group,
            notes=notes,
        )
        if products:
            self._both(data, answer, days, products)
        if group is not Group.NONE:
            worst = request.sort is Sort.WORST
            query = sql.sales_sql(group, measure, days, products, data.columns, worst=worst)
            lines = data.lines(query)
            if not lines:
                # The column is there, but empty: the file said nothing about it.
                missing = sql.needed_columns(group, measure)[-1]
                return _only(request, _say(f"missing.{_MISSING[missing]}"))
            self._split(answer, lines, worst=worst)
        return answer

    @staticmethod
    def _both(data: ChatData, answer: ChatAnswer, days: Days | None, products: list[str]) -> None:
        """Of a product, people want to know how many and how much."""
        pairs = {Measure.MONEY: Measure.UNITS, Measure.UNITS: Measure.MONEY}
        other = pairs.get(answer.measure)
        if other is None or any(
            column not in data.columns for column in sql.needed_columns(Group.NONE, other)
        ):
            return
        value = data.number(sql.sales_sql(Group.NONE, other, days, products, data.columns))
        is_money = other is Measure.MONEY
        answer.sentences.append(
            _say("also_money", amount=value) if is_money else _say("also_units", units=value)
        )

    @staticmethod
    def _split(answer: ChatAnswer, lines: list[Line], *, worst: bool) -> None:
        """Add the list, and say who is first (or last) in it."""
        group = answer.group
        first = (min if worst else max)(lines, key=lambda line: line.value)
        if group in (Group.MONTH, Group.WEEKDAY):
            lines = sorted(lines, key=lambda line: line.label)
        if group is Group.WEEKDAY:
            answer.notes.append(_say("weekday_note"))
        if len(lines) > 1:
            end = "last" if worst else "first"
            answer.sentences.append(
                _say(f"{end}.{group.value}", label=first.label, value=first.value)
            )
        answer.lines = lines

    @staticmethod
    def _nothing(request: ChatRequest, days: Days | None, known: Days | None) -> ChatAnswer:
        if days is None or known is None:
            return _only(request, _say("nothing"))
        first, last = (day.isoformat() for day in known)
        answer = _only(request, _say("nothing_then", start=first, end=last))
        answer.notes.append(_counted(days))
        return answer

    def _change(self, data: ChatData, request: ChatRequest) -> ChatAnswer:
        """The last month against the one before, and the products that made the change."""
        if "fact_sales.total" not in data.columns:
            return _only(request, _say("missing.sales"))
        known = data.days("fact_sales")
        if known is None:
            return _only(request, _say("missing.date"))
        months = months_to_compare(known, data.today)
        if months is None:
            return _only(request, _say("one_month_only"))
        before, last = (
            data.number(sql.sales_sql(Group.NONE, Measure.MONEY, days, None, data.columns))
            for days in months
        )
        if before <= 0:
            return _only(request, _say("one_month_only"))
        ratio = (last - before) / before
        way = "same" if abs(ratio) < SAME else "up" if ratio > 0 else "down"
        answer = _only(
            request,
            _say(
                f"change.{way}",
                amount=last,
                amount_before=before,
                percent=round(abs(ratio) * 100),
                month=months[1][0].strftime("%Y-%m"),
                before=months[0][0].strftime("%Y-%m"),
            ),
        )
        answer.notes = [_counted(months[1]), _counted(months[0])]
        if "fact_sales.product_key" not in data.columns:
            return answer
        moved = self._movers(data, *months)
        down = [line for line in moved if line.value < 0][:MAX_MOVERS]
        up = [line for line in reversed(moved) if line.value > 0][:MAX_MOVERS]
        answer.lines = [*down, *up] if ratio < 0 else [*up, *down]
        answer.group = Group.PRODUCT
        if answer.lines:
            answer.sentences.append(_say("change.movers"))
        return answer

    @staticmethod
    def _movers(data: ChatData, before: Days, last: Days) -> list[Line]:
        """How much more or less each product sold: first the biggest fall."""
        change: dict[str, float] = {}
        for days, sign in ((before, -1), (last, 1)):
            query = sql.sales_sql(
                Group.PRODUCT, Measure.MONEY, days, None, data.columns, limit=MAX_PRODUCTS
            )
            for line in data.lines(query):
                change[line.label] = change.get(line.label, 0) + sign * line.value
        lines = [Line(label=name, value=round(value, 2)) for name, value in change.items()]
        return sorted(lines, key=lambda line: (line.value, line.label))

    # ------------------------------------------------------------ stock and orders

    def _stock(self, data: ChatData, request: ChatRequest) -> ChatAnswer:
        if "fact_stock.stock" not in data.columns:
            return _only(request, _say("missing.stock"))
        products: list[str] | None = None
        if request.product:
            products = data.products(request.product)
            if not products:
                return _only(request, _say("no_product", product=request.product))
        lines = data.lines(sql.stock_sql(products, data.columns))
        if not lines:
            return _only(request, _say("no_stock", product=request.product))
        key = "stock_product" if products else "stock_total"
        answer = ChatAnswer(
            request=request,
            sentences=[_say(key, value=sum(line.value for line in lines), product=request.product)],
            measure=Measure.UNITS,
            group=Group.PRODUCT,
            lines=lines[: sql.MAX_LINES],
        )
        if len(lines) > sql.MAX_LINES:
            answer.notes.append(_say("least_first", count=sql.MAX_LINES))
        if data.build.stock_date:
            answer.notes.append(_say("stock_day", start=data.build.stock_date.isoformat()))
        return answer

    def _order(self, data: ChatData, request: ChatRequest) -> ChatAnswer:
        if "fact_stock.stock" not in data.columns:
            return _only(request, _say("missing.stock"))
        orders = data.build.orders
        if request.product:
            wanted = find_products(request.product, {o.product: o.product for o in orders})
            if not wanted:
                products = data.products(request.product)
                if not products:
                    key = "no_product"
                elif data.lines(sql.stock_sql(products, data.columns)):
                    key = "not_needed"
                else:
                    key = "no_stock"
                return _only(request, _say(key, product=request.product))
            orders = [line for line in orders if line.product in wanted]
        if not orders:
            return _only(request, Sentence(key="orders.none"))
        answer = ChatAnswer(
            request=request,
            sentences=[_say("order", count=len(orders))],
            measure=Measure.UNITS,
            group=Group.PRODUCT,
            lines=[Line(label=line.product, value=line.units) for line in orders],
            notes=[Sentence(key="orders.how")],
        )
        costs = [line.cost for line in orders if line.cost is not None]
        if costs:
            params: dict[str, str | int | float] = {
                "amount": round(sum(costs), 2),
                "count": len(costs),
            }
            answer.sentences.append(Sentence(key="orders.total", params=params))
        return answer

    def _idle(self, data: ChatData, request: ChatRequest) -> ChatAnswer:
        for column, what in (("fact_stock.stock", "stock"), ("dim_product.cost", "cost")):
            if column not in data.columns:
                return _only(request, _say(f"missing.{what}"))
        chart = data.chart("idle_stock")
        if chart is None:
            return _only(request, _say("no_idle"))
        pairs = zip(chart.labels, chart.values, strict=True)
        return ChatAnswer(
            request=request,
            sentences=[_say("idle", amount=round(sum(chart.values), 2), count=len(chart.values))],
            group=Group.PRODUCT,
            lines=[Line(label=label, value=value) for label, value in pairs],
        )

    # ------------------------------------------------------------ the rest

    def _forecast(self, data: ChatData, request: ChatRequest) -> ChatAnswer:
        expected = forecast(data.chart("sales_by_month"), data.today)
        if expected is None:
            return _only(request, _say("no_forecast"))
        params: dict[str, str | int | float] = {
            "month": expected.month,
            "low": expected.low,
            "high": expected.high,
            "error": round(expected.error * 100),
        }
        return _only(request, Sentence(key="brief.forecast", params=params))

    def _advice(self, data: ChatData, request: ChatRequest) -> ChatAnswer:
        found = recommendations(data.build, data.today)
        sentences = [Sentence(key=f"brief.{r.code}", params=r.params) for r in found]
        return _only(request, *(sentences or [Sentence(key="brief.nothing")]))

    def _expenses(self, data: ChatData, request: ChatRequest) -> ChatAnswer:
        if "fact_expenses.amount" not in data.columns:
            return _only(request, _say("missing.expenses"))
        known = data.days("fact_expenses")
        if known is None and request.period is not Period.ALL:
            return _only(request, _say("missing.date"))
        days = period_days(request, known, data.today) if known else None
        total = data.number(sql.expenses_sql(days, split=False))
        if not total:
            return self._nothing(request, days, known)
        answer = _only(request, _say("spent", amount=total))
        answer.lines = data.lines(sql.expenses_sql(days, split=True))
        if counted := days or known:
            answer.notes.append(_counted(counted))
        return answer

    # ------------------------------------------------------------ log

    def _record(
        self, company_id: str, user: str, action: str, sql: str | None = None, **detail: object
    ) -> None:
        with self._sessions.begin() as session:
            self._audit.record(session, company_id, user, action, sql, **detail)
