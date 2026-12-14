"""Month close: a new month goes from file to report with as little work as possible.

Only the decisions the client already made (their own and the remembered rules) are
applied on their own. Anything new waits for a person, as on the review screen.
Each close is timed in the audit log, to know how long a month of a client takes.
"""

import datetime as dt
from enum import StrEnum
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from dataguia.audit.log import AuditLog
from dataguia.modeling.decisions import safe_cards
from dataguia.modeling.gold import GoldService
from dataguia.modeling.gold_models import ModelStatus
from dataguia.modeling.review import ReviewService
from dataguia.modeling.review_models import Review
from dataguia.storage.metadata import AuditEntry

STARTED = "month_close_started"
FINISHED = "month_close_finished"


class PendingKind(StrEnum):
    """What a person still has to do. Its text is ``closing.pending.<value>``."""

    FIX = "fix"
    """New fixes that lose nothing: one click approves them all."""
    QUESTION = "question"
    RELATION = "relation"
    MONTHS = "months"
    BLOCKED = "blocked"
    """Something the model needs that no answer gives, like a missing column."""


class Pending(BaseModel):
    """How many of one kind of decision are left."""

    kind: PendingKind
    count: int


class MonthClose(BaseModel):
    """Where the close of a client's month stands."""

    closed: bool
    pending: list[Pending]
    from_rules: int = 0
    """Answers given by the remembered rules, without asking."""
    started_at: dt.datetime
    finished_at: dt.datetime | None = None
    minutes: float | None = None


def minutes_between(start: dt.datetime, end: dt.datetime) -> float:
    """Minutes, with one decimal."""
    return round((end - start).total_seconds() / 60, 1)


def pending_decisions(review: Review, model: ModelStatus) -> list[Pending]:
    """Everything a person has to decide before the month can be applied.

    The same questions the review screen asks; the day of the stock count is not one:
    without an answer it is the day the file was uploaded.
    """
    fixes = questions = 0
    for table in review.tables:
        safe = {card.finding.id for card in safe_cards(table)}
        for card in table.cards:
            if card.decision is not None or card.settled or not card.finding.options:
                continue
            if card.finding.id in safe:
                fixes += 1
            else:
                questions += 1
    counts = {
        PendingKind.FIX: fixes,
        PendingKind.QUESTION: questions,
        PendingKind.RELATION: sum(item.accepted is None for item in review.relations),
        PendingKind.MONTHS: sum(overlap.add is None for overlap in model.overlaps),
    }
    return [Pending(kind=kind, count=count) for kind, count in counts.items() if count]


def _blocked(model: ModelStatus) -> list[Pending]:
    count = sum(problem.blocking for problem in model.problems)
    if model.current is None or model.outdated:
        count = max(count, 1)
    return [Pending(kind=PendingKind.BLOCKED, count=count)] if count else []


def _moment(detail: dict[str, Any]) -> dt.datetime:
    return dt.datetime.fromisoformat(str(detail["started_at"]))


class MonthCloseService:
    """Closes a client's month and times it."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        audit: AuditLog,
        review: ReviewService,
        gold: GoldService,
    ) -> None:
        self._sessions = sessions
        self._audit = audit
        self._review = review
        self._gold = gold

    def close(self, company_id: str, user: str) -> MonthClose:
        """Apply what was already decided, if nothing new needs a person."""
        started = self._start(company_id, user)
        review = self._review.review(company_id)
        from_rules = sum(
            bool(card.decision and card.decision.from_rule)
            for table in review.tables
            for card in table.cards
        )
        model = self._gold.status(company_id)
        pending = pending_decisions(review, model)
        if not review.tables:
            # No file yet: nothing to apply, and the model can't be built.
            pending = _blocked(model)
        if pending:
            return MonthClose(
                closed=False, pending=pending, from_rules=from_rules, started_at=started
            )
        if not review.applied:
            model = self._review.apply(company_id, user, None, review.token).model
        finished = self.finish(company_id, user, model)
        if finished is None:
            # Some questions only show once the new month is clean, like days it repeats.
            left = pending_decisions(self._review.review(company_id), model) + _blocked(model)
            return MonthClose(closed=False, pending=left, from_rules=from_rules, started_at=started)
        return finished.model_copy(update={"from_rules": from_rules})

    def finish(self, company_id: str, user: str, model: ModelStatus) -> MonthClose | None:
        """End the open close if the model is ready. ``None`` if nothing ended."""
        if _blocked(model) or any(overlap.add is None for overlap in model.overlaps):
            return None
        with self._sessions.begin() as session:
            started = self._open(session, company_id)
            if started is None:
                return None
            now = dt.datetime.now(dt.UTC)
            minutes = minutes_between(started, now)
            self._audit.record(
                session,
                company_id,
                user,
                FINISHED,
                started_at=started.isoformat(),
                finished_at=now.isoformat(),
                minutes=minutes,
            )
        return MonthClose(
            closed=True, pending=[], started_at=started, finished_at=now, minutes=minutes
        )

    def last_minutes(self) -> dict[str, float]:
        """Company -> minutes of its last finished close."""
        with self._sessions() as session:
            query = select(AuditEntry).where(AuditEntry.action == FINISHED).order_by(AuditEntry.id)
            return {entry.company_id: entry.detail["minutes"] for entry in session.scalars(query)}

    def _start(self, company_id: str, user: str) -> dt.datetime:
        """The start of the open close, or a new one. A retry keeps the first start."""
        with self._sessions.begin() as session:
            started = self._open(session, company_id)
            if started is None:
                started = dt.datetime.now(dt.UTC)
                self._audit.record(
                    session, company_id, user, STARTED, started_at=started.isoformat()
                )
            return started

    @staticmethod
    def _open(session: Session, company_id: str) -> dt.datetime | None:
        last = session.scalar(
            select(AuditEntry)
            .where(AuditEntry.company_id == company_id, AuditEntry.action.in_([STARTED, FINISHED]))
            .order_by(AuditEntry.id.desc())
        )
        return _moment(last.detail) if last and last.action == STARTED else None
