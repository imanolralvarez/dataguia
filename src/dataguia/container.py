"""Builds the app's services once and shares them. Nothing touches disk until used."""

import datetime as dt
from functools import cached_property

from sqlalchemy.orm import Session, sessionmaker

from dataguia.advisor.explain import ExplainService
from dataguia.advisor.service import AdvisorService
from dataguia.agent.chat import ChatService
from dataguia.agent.service import AgentService
from dataguia.audit.log import AuditLog
from dataguia.auth import AuthService
from dataguia.bi.clients import list_clients
from dataguia.llm import LLMProvider, create_provider
from dataguia.llm.metering import CallLedger
from dataguia.modeling.cleaning import CleaningService
from dataguia.modeling.closing import MonthCloseService
from dataguia.modeling.gold import GoldService
from dataguia.modeling.review import ReviewService
from dataguia.modeling.snapshots import SnapshotService
from dataguia.settings import Settings
from dataguia.sql_guard import SqlGuard
from dataguia.storage.backup import BackupService
from dataguia.storage.demo import SWEEPER, DemoSweeper
from dataguia.storage.metadata import create_metadata_engine
from dataguia.storage.nightly import NightlyBackup
from dataguia.storage.profile import ProfileService
from dataguia.storage.uploads import UploadService
from dataguia.storage.warehouse import WarehouseService
from dataguia.storage.workspace import Workspace


class Container:
    """Every service of the app, wired with the same settings."""

    def __init__(self, settings: Settings, llm: LLMProvider | None = None) -> None:
        self.settings = settings
        self._llm = llm

    @cached_property
    def auth(self) -> AuthService:
        """The operator's login and open sessions."""
        return AuthService(self.settings.auth)

    @cached_property
    def sessions(self) -> sessionmaker[Session]:
        """Factory of metadata sessions."""
        secret = self.settings.metadata_url
        url = secret.get_secret_value() if secret else None
        if url is None:
            self.settings.data_dir.mkdir(parents=True, exist_ok=True)
            url = f"sqlite:///{(self.settings.data_dir / 'metadata.sqlite3').as_posix()}"
        return sessionmaker(create_metadata_engine(url), expire_on_commit=False)

    def workspace(self, company_id: str) -> Workspace:
        """Return the private workspace of a company."""
        return Workspace(self.settings.data_dir, company_id, self.settings.duckdb_memory_limit)

    @cached_property
    def audit(self) -> AuditLog:
        """The audit log."""
        return AuditLog(self.sessions)

    @cached_property
    def profiles(self) -> ProfileService:
        """The name and color of each company's report."""
        return ProfileService(self.sessions, self.audit)

    @cached_property
    def uploads(self) -> UploadService:
        """Upload and bronze layer service."""
        return UploadService(
            sessions=self.sessions,
            audit=self.audit,
            workspace=self.workspace,
            limits=self.settings.ingestion,
            max_upload_mb=self.settings.max_upload_mb,
            max_company_mb=self.settings.max_company_mb,
            type_threshold=self.settings.validation.type_threshold,
        )

    @cached_property
    def guard(self) -> SqlGuard:
        """The SQL Guard."""
        return SqlGuard(max_rows=self.settings.query_max_rows)

    @cached_property
    def cleaning(self) -> CleaningService:
        """Diagnosis, decisions and silver layer service."""
        return CleaningService(
            sessions=self.sessions,
            audit=self.audit,
            uploads=self.uploads,
            workspace=self.workspace,
            guard=self.guard,
            config=self.settings.validation,
            timeout_seconds=self.settings.query_timeout_seconds,
            rule_similarity=self.settings.rule_similarity,
        )

    @cached_property
    def advisor(self) -> AdvisorService:
        """Advisor service."""
        return AdvisorService(self.uploads, self.cleaning, self.settings.advisor)

    @cached_property
    def llm(self) -> LLMProvider | None:
        """The AI provider, or ``None`` when AI is off."""
        return self._llm or create_provider(self.settings.llm)

    @cached_property
    def ledger(self) -> CallLedger:
        """Daily limit of the calls that leave this computer."""
        return CallLedger(self.sessions, self.audit, self.settings.llm.max_calls_per_day)

    @cached_property
    def explainer(self) -> ExplainService:
        """Service that explains tables with AI."""
        return ExplainService(
            sessions=self.sessions,
            audit=self.audit,
            uploads=self.uploads,
            cleaning=self.cleaning,
            provider=self.llm,
            ledger=self.ledger,
            config=self.settings.llm,
        )

    @cached_property
    def gold(self) -> GoldService:
        """Gold layer service."""
        return GoldService(
            sessions=self.sessions,
            audit=self.audit,
            uploads=self.uploads,
            cleaning=self.cleaning,
            workspace=self.workspace,
            guard=self.guard,
            config=self.settings.gold,
            advisor_config=self.settings.advisor,
            timeout_seconds=self.settings.query_timeout_seconds,
        )

    @cached_property
    def review(self) -> ReviewService:
        """Review of every table and single apply."""
        return ReviewService(self.uploads, self.cleaning, self.gold, self.snapshots)

    @cached_property
    def closing(self) -> MonthCloseService:
        """Month close of each client, timed."""
        return MonthCloseService(self.sessions, self.audit, self.review, self.gold)

    @cached_property
    def warehouse(self) -> WarehouseService:
        """The business's own database, if there is one."""
        return WarehouseService(
            self.settings.warehouse_url, self.sessions, self.audit, self.workspace
        )

    @cached_property
    def backup(self) -> BackupService:
        """The whole company as one zip."""
        return BackupService(
            self.sessions, self.audit, self.workspace, self.settings.max_company_mb
        )

    @cached_property
    def demo_sweeper(self) -> DemoSweeper:
        """Deletes the public demo's idle companies."""
        return DemoSweeper(
            self.settings.data_dir / "companies",
            lambda company: self.backup.delete(company, SWEEPER, confirm=company),
            dt.timedelta(hours=self.settings.demo.keep_hours),
        )

    @cached_property
    def nightly_backup(self) -> NightlyBackup | None:
        """Every company's backup once a day, if a folder is set."""
        folder = self.settings.backup.dir
        if folder is None:
            return None
        return NightlyBackup(
            folder,
            # Only the IDs are used, so the day given for the clients' state doesn't matter.
            lambda: [
                client.company_id
                for client in list_clients(self.sessions, self.gold, dt.datetime.now(dt.UTC).date())
            ],
            self.backup.build,
            self.settings.backup.keep_days,
            self.settings.validation.timezone,
        )

    @cached_property
    def snapshots(self) -> SnapshotService:
        """Copies to go back to."""
        return SnapshotService(
            self.sessions, self.audit, self.workspace, self.settings.query_timeout_seconds
        )

    @cached_property
    def chat(self) -> ChatService:
        """Answers questions about the numbers."""
        return ChatService(
            sessions=self.sessions,
            audit=self.audit,
            gold=self.gold,
            workspace=self.workspace,
            guard=self.guard,
            provider=self.llm,
            ledger=self.ledger,
            llm_config=self.settings.llm,
            timeout_seconds=self.settings.query_timeout_seconds,
            today=self.cleaning.today,
        )

    @cached_property
    def agent(self) -> AgentService:
        """Agent that studies the pending questions."""
        return AgentService(
            sessions=self.sessions,
            audit=self.audit,
            uploads=self.uploads,
            cleaning=self.cleaning,
            gold=self.gold,
            review=self.review,
            provider=self.llm,
            ledger=self.ledger,
            config=self.settings.agent,
            llm_config=self.settings.llm,
            validation=self.settings.validation,
            sure_match=self.settings.advisor.sure_match,
        )
