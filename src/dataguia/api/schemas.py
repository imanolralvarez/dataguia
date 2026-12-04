"""Pydantic models shared by the API and its client."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Answer of ``GET /health``."""

    status: Literal["ok", "unavailable"]
    version: str


class TablePreview(BaseModel):
    """First rows of a table."""

    columns: list[str]
    rows: list[list[str | None]]
