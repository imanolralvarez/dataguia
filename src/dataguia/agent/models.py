"""Data structures of the agent that studies the pending questions."""

from enum import StrEnum

from pydantic import BaseModel, Field

from dataguia.advisor.models import Relation

ASK_USER = "ask_user"
LEAVE = "leave"
YES = "yes"
NO = "no"
CONNECTION = "connection"


class AgentConfig(BaseModel):
    """Limits of the agent. Set with ``DATAGUIA_AGENT__<NAME>``."""

    enabled: bool = True
    """It also needs the AI to be on."""
    max_steps: int = Field(default=12, ge=1)
    max_seconds: float = Field(default=900, gt=0)
    max_runs: int = Field(default=32, ge=1)
    """Runs remembered at the same time, for all the companies."""


class AgentLimitError(Exception):
    """The run has no time left, or the question was already studied."""


class Tool(StrEnum):
    """Everything the agent can do. The code does it; the model only chooses."""

    MEASURE_OPTION = "measure_option"
    COMPARE_PRODUCT = "compare_product"
    CHECK_CONNECTION = "check_connection"
    CHECK_QUALITY = "check_quality"


class Evidence(BaseModel):
    """Something the code measured. Its text is ``agent_evidence.<code>``."""

    code: str
    params: dict[str, str | int | float]


class PlanItem(BaseModel):
    """What the agent will do about a question."""

    key: str
    problem: str
    """Code of the finding, or ``connection``."""
    table: str
    columns: list[str]
    steps: list[Tool]
    why: str
    """Written by the model: it must be shown escaped."""


class AgentRun(BaseModel):
    """A plan waiting for the user to start it."""

    id: str
    items: list[PlanItem]
    left_out: int
    """Questions that didn't fit in the limit of steps."""


class Recommendation(BaseModel):
    """What the agent suggests. Only the user decides."""

    key: str
    choice: str
    """An option of the finding, ``leave``, ``yes``, ``no`` or ``ask_user``."""
    reason: str | None
    """Written by the model: it must be shown escaped."""
    evidence: list[Evidence]
    note: str | None
    """Why the code changed the choice to ``ask_user``. Its text is ``agent_notes.<note>``."""


def finding_key(table_id: str, finding_id: str) -> str:
    """Identify the question about a finding."""
    return f"{table_id}_{finding_id}"


def relation_key(relation: Relation) -> str:
    """Identify the question about a connection."""
    return (
        f"{relation.left_table}.{relation.left_column}"
        f"-{relation.right_table}.{relation.right_column}"
    )
