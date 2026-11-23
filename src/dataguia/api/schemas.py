"""Pydantic models shared by the API and its client."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Answer of ``GET /health``."""

    status: Literal["ok"]
    version: str
