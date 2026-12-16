"""What can be asked in the chat and how it is answered.

The model only turns a question into a ``ChatRequest``: choices from closed lists. The code
checks it, calculates the answer and writes it with texts from ``locales/``.
"""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from dataguia.profiling.values import normalize_text


class Topic(StrEnum):
    """What the question is about."""

    SALES = "sales"
    CHANGE = "change"
    STOCK = "stock"
    ORDER = "order"
    IDLE = "idle"
    FORECAST = "forecast"
    ADVICE = "advice"
    EXPENSES = "expenses"
    MEANING = "meaning"
    HELP = "help"
    OTHER = "other"


class Group(StrEnum):
    """How to split the sales."""

    NONE = "none"
    PRODUCT = "product"
    CATEGORY = "category"
    CUSTOMER = "customer"
    SELLER = "seller"
    BRANCH = "branch"
    MONTH = "month"
    WEEKDAY = "weekday"
    DAY = "day"


class Measure(StrEnum):
    """What to add up."""

    MONEY = "money"
    UNITS = "units"
    INVOICES = "invoices"
    PROFIT = "profit"


class Period(StrEnum):
    """Which days count. The code turns it into dates."""

    ALL = "all"
    TODAY = "today"
    YESTERDAY = "yesterday"
    LAST_7_DAYS = "last_7_days"
    LAST_30_DAYS = "last_30_days"
    THIS_MONTH = "this_month"
    LAST_MONTH = "last_month"
    ONE_MONTH = "one_month"
    THIS_YEAR = "this_year"


class Sort(StrEnum):
    """Which end of the list is wanted."""

    BEST = "best"
    WORST = "worst"


class Term(StrEnum):
    """Words of the reports that can be explained."""

    NONE = "none"
    NET_SALES = "net_sales"
    RETURNS = "returns"
    UNITS = "units"
    INVOICES = "invoices"
    AVERAGE_TICKET = "average_ticket"
    GROSS_MARGIN = "gross_margin"
    STOCK_UNITS = "stock_units"
    EXPENSES = "expenses"
    ABC = "abc"


class HelpTopic(StrEnum):
    """Things the person may want to do in the app."""

    NONE = "none"
    UPLOAD = "upload"
    REVIEW = "review"
    UNDO = "undo"
    REPORT = "report"
    PRIVACY = "privacy"


# "What product sells the most?" names no product, but small models copy the word.
_NO_PRODUCT = frozenset({"producto", "productos", "product", "products", "cosas", "mercancia"})


class ChatRequest(BaseModel):
    """A question, understood. It is also what the suggestion buttons send."""

    model_config = ConfigDict(extra="forbid")

    topic: Topic
    group: Group = Group.NONE
    measure: Measure = Measure.MONEY
    period: Period = Period.ALL
    month: int = Field(default=0, ge=0, le=12)
    """Only for ``one_month``."""
    product: str = Field(default="", max_length=80)
    """Words of the question that name a product."""
    sort: Sort = Sort.BEST
    term: Term = Term.NONE
    help: HelpTopic = HelpTopic.NONE

    @field_validator("product")
    @classmethod
    def _real_product(cls, text: str) -> str:
        return "" if normalize_text(text) in _NO_PRODUCT else text.strip()


class Sentence(BaseModel):
    """A sentence of the answer: a key of ``locales/`` and its values."""

    key: str
    params: dict[str, str | int | float] = {}


class Line(BaseModel):
    """A row of the answer."""

    label: str
    """Comes from the files: it must be shown escaped."""
    value: float


class ChatAnswer(BaseModel):
    """An answer. No word and no number in it was written by the model."""

    request: ChatRequest
    sentences: list[Sentence]
    measure: Measure = Measure.MONEY
    """What the values are."""
    group: Group = Group.NONE
    lines: list[Line] = []
    notes: list[Sentence] = []
    """Which days and products were counted, and what to be careful with."""
    sql: list[str] = []


class ReadAnswer(BaseModel):
    """What the model understood when the owner answered a question in their words."""

    choice: str
    """A button of the question, ``explain`` or ``ask_user``."""
