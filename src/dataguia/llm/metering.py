"""Daily limit and record of the calls that leave this computer."""

import datetime as dt
import threading
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from dataguia.audit.log import AuditLog
from dataguia.llm.provider import Completion, LLMError, LLMErrorCode, LLMProvider, Message
from dataguia.storage.metadata import AuditEntry

CALLED = "ai_called"
ANSWERED = "ai_answered"


class CallLedger:
    """Counts the calls of each company. Days are in UTC."""

    def __init__(
        self, sessions: sessionmaker[Session], audit: AuditLog, max_calls_per_day: int
    ) -> None:
        self._sessions = sessions
        self._audit = audit
        self._limit = max_calls_per_day
        self._lock = threading.Lock()

    def reserve(self, company_id: str, user: str, provider: LLMProvider) -> None:
        """Write the call down before making it, so a failure counts too."""
        today = dt.datetime.now(dt.UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        with self._lock, self._sessions.begin() as session:
            query = (
                select(func.count())
                .select_from(AuditEntry)
                .where(
                    AuditEntry.company_id == company_id,
                    AuditEntry.action == CALLED,
                    AuditEntry.created_at >= today,
                )
            )
            if (session.scalar(query) or 0) >= self._limit:
                raise LLMError(LLMErrorCode.DAILY_LIMIT)
            self._audit.record(
                session,
                company_id,
                user,
                CALLED,
                None,
                provider=provider.name,
                model=provider.model,
            )

    def record(self, company_id: str, user: str, answer: Completion) -> None:
        """Write down who answered and how much it took."""
        with self._sessions.begin() as session:
            self._audit.record(
                session,
                company_id,
                user,
                ANSWERED,
                None,
                model=answer.model,
                input_tokens=answer.input_tokens,
                output_tokens=answer.output_tokens,
            )

    def meter(self, provider: LLMProvider, company_id: str, user: str) -> LLMProvider:
        """Wrap a remote provider. A local one is free and stays here, so it isn't metered."""
        return provider if provider.is_local else _Metered(provider, self, company_id, user)


class _Metered:
    """A remote provider that counts every call, also the retries of a bad answer."""

    def __init__(
        self, provider: LLMProvider, ledger: CallLedger, company_id: str, user: str
    ) -> None:
        self.name = provider.name
        self.model = provider.model
        self.is_local = provider.is_local
        self._provider = provider
        self._ledger = ledger
        self._company_id = company_id
        self._user = user

    def complete(self, messages: list[Message], schema: dict[str, Any]) -> Completion:
        """Check the limit, ask and write it down."""
        self._ledger.reserve(self._company_id, self._user, self._provider)
        answer = self._provider.complete(messages, schema)
        self._ledger.record(self._company_id, self._user, answer)
        return answer

    def check(self) -> LLMErrorCode | None:
        """Same as the provider."""
        return self._provider.check()
