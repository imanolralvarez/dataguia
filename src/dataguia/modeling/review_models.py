"""Data structures of the review screen and its single "apply"."""

import datetime as dt

from pydantic import BaseModel

from dataguia.modeling.decisions import Diagnosis, SilverSummary
from dataguia.modeling.gold_models import ModelStatus, RelationStatus


class Review(BaseModel):
    """Everything there is to decide, for all the tables together."""

    tables: list[Diagnosis]
    relations: list[RelationStatus]
    """Connections the model needs, asked before anything is cleaned."""
    stock_table: str | None
    """Inventory whose day has to be asked."""
    stock_date: dt.date | None
    """Day already answered for that same inventory."""
    unused_tables: list[str]
    """Tables that won't enter the model, because a newer one of the same kind will."""
    applied: bool
    """Whether the clean tables and the model already match the decisions."""


class ApplyResult(BaseModel):
    """What changed. Only the tables that had something new are here."""

    tables: list[SilverSummary]
    model: ModelStatus
