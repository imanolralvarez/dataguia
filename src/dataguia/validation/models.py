"""Structured findings: what was found, how serious it is and how to fix it."""

import hashlib
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator, model_validator

from dataguia.regional import DEFAULT_TIMEZONE, known_zones

ParamValue = str | int | float


class ValidationConfig(BaseModel):
    """Every threshold of the validations. Set with ``DATAGUIA_VALIDATION__<NAME>``."""

    type_threshold: float = Field(default=0.9, gt=0.5, le=1)
    outlier_iqr_factor: float = Field(default=3.0, gt=0)
    outlier_min_values: int = Field(default=20, ge=4)
    outlier_min_peers: int = Field(default=2, ge=1)
    """Other sales a product needs to know what is usual for it."""
    outlier_peer_ratio: float = Field(default=3.0, ge=1)
    """How many times the usual value of its product is still normal."""
    zero_max_ratio: float = Field(default=0.1, ge=0, le=1)
    max_future_days: int = Field(default=1, ge=0)
    oldest_year: int = 1990
    similarity: float = Field(default=0.85, gt=0, le=1)
    similarity_max_distinct: int = 300
    key_unique_ratio: float = Field(default=0.95, gt=0, le=1)
    coherence_tolerance: float = Field(default=0.01, ge=0)
    coherence_max_ratio: float = Field(default=0.5, gt=0, le=1)
    tax_rates: tuple[float, ...] = (0.07, 0.1, 0.15)
    """What the ITBMS can be: the general rate, alcohol and lodging, and tobacco."""
    tax_min_ratio: float = Field(default=0.2, gt=0, le=1)
    """Share of the taxed rows that must show the tax inside the total. The ones that show
    the opposite can't be more than this share of those."""
    total_row_empty_ratio: float = Field(default=1 / 3, gt=0, le=1)
    max_examples: int = Field(default=6, ge=1)
    max_rows_per_fix: int = Field(default=1000, ge=1)
    weight_completeness: float = 0.35
    weight_validity: float = 0.35
    weight_uniqueness: float = 0.15
    weight_consistency: float = 0.15
    timezone: str = DEFAULT_TIMEZONE
    """The business's zone: what "today" and "the upload day" mean."""

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        if value not in known_zones():
            raise ValueError("unknown time zone")
        return value

    @model_validator(mode="after")
    def _weights_add_up(self) -> "ValidationConfig":
        total = sum(self.weights.values())
        if abs(total - 1) > 1e-9:
            raise ValueError("The score weights must add up to 1")
        return self

    @property
    def weights(self) -> dict[str, float]:
        """Weight of each part of the score."""
        return {
            "completeness": self.weight_completeness,
            "validity": self.weight_validity,
            "uniqueness": self.weight_uniqueness,
            "consistency": self.weight_consistency,
        }


class Severity(StrEnum):
    """How serious a finding is, worst first."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class FindingCode(StrEnum):
    """Every problem the validations can detect."""

    TYPE_CONVERSION = "type_conversion"
    TYPE_MISMATCH = "type_mismatch"
    TYPE_UNCLEAR = "type_unclear"
    DATE_CONVERSION = "date_conversion"
    DATE_MIXED_FORMATS = "date_mixed_formats"
    DATE_EXCEL_SERIAL = "date_excel_serial"
    DATE_IMPOSSIBLE = "date_impossible"
    DATE_FUTURE = "date_future"
    DATE_TOO_OLD = "date_too_old"
    DATE_AMBIGUOUS = "date_ambiguous"
    DATE_HAS_TIME = "date_has_time"
    NUMBER_MIXED_FORMAT = "number_mixed_format"
    NUMBER_NEGATIVE = "number_negative"
    NUMBER_OUTLIER = "number_outlier"
    RETURNS_FOUND = "returns_found"
    NUMBER_ZERO = "number_zero"
    TEXT_WHITESPACE = "text_whitespace"
    TEXT_VARIANTS = "text_variants"
    TEXT_SIMILAR = "text_similar"
    CATALOG_UNKNOWN = "catalog_unknown"
    TOTAL_ROWS = "total_rows"
    DUPLICATE_ROWS = "duplicate_rows"
    REPEATED_ROWS = "repeated_rows"
    TOTAL_LARGER = "total_larger"
    DUPLICATE_KEY = "duplicate_key"
    EMPTY_KEY = "empty_key"
    TAX_IN_TOTAL = "tax_in_total"
    COHERENCE_TOTAL = "coherence_total"
    COHERENCE_DATES = "coherence_dates"
    NEGATIVE_STOCK = "negative_stock"


class FixId(StrEnum):
    """Every correction the app knows how to propose. Labels are ``fixes.<id>``."""

    DROP_TOTALS = "drop_totals"
    TRIM = "trim"
    UNIFY = "unify"
    USE_CATALOG = "use_catalog"
    DROP_DUPLICATES = "drop_duplicates"
    CLEAR = "clear"
    CONVERT = "convert"
    DAY_FIRST = "day_first"
    MONTH_FIRST = "month_first"
    POINT = "point"
    COMMA = "comma"
    MAKE_POSITIVE = "make_positive"
    RECOMPUTE_TOTAL = "recompute_total"
    TAKE_OUT_TAX = "take_out_tax"


# Corrections run in this order, whatever order the user approves them: first the rows
# that aren't data go away, then the text is tidied up, then duplicates go away, then
# types change, then numbers are computed. The tax goes last: it needs both numbers right.
FIX_STAGE: dict[FixId, int] = {
    FixId.DROP_TOTALS: 0,
    FixId.TRIM: 1,
    FixId.UNIFY: 2,
    FixId.USE_CATALOG: 2,
    FixId.DROP_DUPLICATES: 3,
    FixId.CLEAR: 4,
    FixId.CONVERT: 5,
    FixId.DAY_FIRST: 5,
    FixId.MONTH_FIRST: 5,
    FixId.POINT: 5,
    FixId.COMMA: 5,
    FixId.MAKE_POSITIVE: 6,
    FixId.RECOMPUTE_TOTAL: 6,
    FixId.TAKE_OUT_TAX: 7,
}


class Example(BaseModel):
    """A real value and the row it comes from."""

    row: int
    value: str
    suggestion: str | None = None
    cells: dict[str, str | None] = {}
    """The whole row, for problems with something to decide: a number alone says little."""


class FixOption(BaseModel):
    """One way to fix a finding, as SQL over a table called ``target``."""

    id: FixId
    sql: list[str]
    params: dict[str, ParamValue] = {}
    loses: list[str] = []
    """Values that would become empty."""
    loses_without_totals: list[str] | None = None
    """The same, if the total rows are removed first. ``None`` if they change nothing."""
    is_default: bool = False
    reusable: bool = True
    """Whether the same fix makes sense on the next file. Row-specific fixes don't."""


class Finding(BaseModel):
    """A problem found in the data. Its text is ``findings.<code>``, translated by the UI."""

    id: str = ""
    code: FindingCode
    severity: Severity
    columns: list[str]
    affected_rows: int
    examples: list[Example] = []
    params: dict[str, ParamValue] = {}
    options: list[FixOption] = []
    confidence: float = Field(default=1.0, ge=0, le=1)
    needs_question: bool = False
    only_by_rule: bool = False
    """The rows don't show it on their own. It only counts if a remembered answer covers it."""
    rows: frozenset[int] = Field(default=frozenset(), exclude=True)
    """Every affected row. Used for the score, never sent to the UI."""

    @model_validator(mode="after")
    def _set_id(self) -> "Finding":
        key = "|".join([self.code.value, *self.columns])
        self.id = hashlib.sha256(key.encode()).hexdigest()[:16]
        return self

    @property
    def default_option(self) -> FixOption | None:
        """The recommended fix, if the app dares to recommend one."""
        return next((option for option in self.options if option.is_default), None)


class QualityScore(BaseModel):
    """Quality from 0 to 100 and its four parts (each from 0 to 1)."""

    total: int
    completeness: float
    validity: float
    uniqueness: float
    consistency: float
