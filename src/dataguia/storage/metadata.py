"""Metadata tables (SQLite in development, Postgres in production).

Every row belongs to a company, and every query must filter by ``company_id``.
"""

import datetime as dt
import uuid
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _new_id() -> str:
    return uuid.uuid4().hex


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class NotFoundError(LookupError):
    """The requested item doesn't exist or belongs to another company."""


class Base(DeclarativeBase):
    """Base of every metadata table."""


class SourceFile(Base):
    """An uploaded file, kept byte by byte."""

    __tablename__ = "source_files"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    company_id: Mapped[str] = mapped_column(String(63), index=True)
    original_name: Mapped[str] = mapped_column(String(255))
    stored_name: Mapped[str] = mapped_column(String(64))
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int]
    uploaded_by: Mapped[str] = mapped_column(String(255))
    uploaded_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class BronzeTable(Base):
    """A table of the bronze layer and where it came from."""

    __tablename__ = "bronze_tables"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    company_id: Mapped[str] = mapped_column(String(63), index=True)
    file_id: Mapped[str] = mapped_column(ForeignKey("source_files.id"), index=True)
    name: Mapped[str] = mapped_column(String(128))
    sheet: Mapped[str | None] = mapped_column(String(255))
    header_row: Mapped[int | None]
    row_count: Mapped[int]
    columns: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Decision(Base):
    """What the user decided about a finding of a table."""

    __tablename__ = "decisions"
    __table_args__ = (UniqueConstraint("table_id", "finding_id"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    company_id: Mapped[str] = mapped_column(String(63), index=True)
    table_id: Mapped[str] = mapped_column(ForeignKey("bronze_tables.id"), index=True)
    finding_id: Mapped[str] = mapped_column(String(16))
    action: Mapped[str] = mapped_column(String(16))
    option_id: Mapped[str | None] = mapped_column(String(32))
    sql: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[str] = mapped_column(String(255))
    decided_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Rule(Base):
    """A decision the user asked to remember for similar files."""

    __tablename__ = "rules"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    company_id: Mapped[str] = mapped_column(String(63), index=True)
    finding_id: Mapped[str] = mapped_column(String(16))
    code: Mapped[str] = mapped_column(String(64))
    finding_columns: Mapped[list[str]] = mapped_column(JSON)
    table_columns: Mapped[list[str]] = mapped_column(JSON)
    action: Mapped[str] = mapped_column(String(16))
    option_id: Mapped[str | None] = mapped_column(String(32))
    loses: Mapped[list[str]] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class SilverBuild(Base):
    """The last clean version of a table, and the decisions it was made with."""

    __tablename__ = "silver_builds"

    table_id: Mapped[str] = mapped_column(ForeignKey("bronze_tables.id"), primary_key=True)
    company_id: Mapped[str] = mapped_column(String(63), index=True)
    build_id: Mapped[str] = mapped_column(String(32), default=_new_id)
    signature: Mapped[str] = mapped_column(String(64))
    built_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class RelationDecision(Base):
    """Whether the user confirmed a connection between two tables."""

    __tablename__ = "relation_decisions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    company_id: Mapped[str] = mapped_column(String(63), index=True)
    left_table: Mapped[str] = mapped_column(String(128))
    left_column: Mapped[str] = mapped_column(String(128))
    right_table: Mapped[str] = mapped_column(String(128))
    right_column: Mapped[str] = mapped_column(String(128))
    accepted: Mapped[bool]
    decided_by: Mapped[str] = mapped_column(String(255))
    decided_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class MonthDecision(Base):
    """Whether a newer load replaces the days it shares with an older one, or adds to them."""

    __tablename__ = "month_decisions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    company_id: Mapped[str] = mapped_column(String(63), index=True)
    newer_table: Mapped[str] = mapped_column(String(128))
    older_table: Mapped[str] = mapped_column(String(128))
    add: Mapped[bool]
    decided_by: Mapped[str] = mapped_column(String(255))
    decided_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class CompanyProfile(Base):
    """How the business is called in its report, and its color."""

    __tablename__ = "company_profiles"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    company_id: Mapped[str] = mapped_column(String(63), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80))
    color: Mapped[str] = mapped_column(String(7))
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class GoldBuild(Base):
    """An attempt to build the gold layer and its result."""

    __tablename__ = "gold_builds"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(String(63), index=True)
    signature: Mapped[str] = mapped_column(String(64))
    published: Mapped[bool]
    result: Mapped[dict[str, Any]] = mapped_column(JSON)
    built_by: Mapped[str] = mapped_column(String(255))
    built_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Snapshot(Base):
    """What was published before the last apply. One per company."""

    __tablename__ = "snapshots"

    company_id: Mapped[str] = mapped_column(String(63), primary_key=True)
    silver: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    gold_id: Mapped[int]
    """Last attempt to build the model, or 0."""
    after: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    """How things ended. Empty while it hasn't finished."""
    taken_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditEntry(Base):
    """One line of the audit log. Entries are only added, never edited."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(String(63), index=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)
    user: Mapped[str] = mapped_column("user_name", String(255))
    action: Mapped[str] = mapped_column(String(64))
    sql: Mapped[str | None] = mapped_column(Text)
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


def create_metadata_engine(url: str) -> Engine:
    """Connect to the metadata database and create missing tables."""
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    return engine
