"""Builds the app's services once and shares them. Nothing touches disk until used."""

from functools import cached_property

from sqlalchemy.orm import Session, sessionmaker

from dataguia.audit.log import AuditLog
from dataguia.settings import Settings
from dataguia.storage.metadata import create_metadata_engine
from dataguia.storage.uploads import UploadService
from dataguia.storage.workspace import Workspace


class Container:
    """Every service of the app, wired with the same settings."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @cached_property
    def sessions(self) -> sessionmaker[Session]:
        """Factory of metadata sessions."""
        url = self.settings.metadata_url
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
    def uploads(self) -> UploadService:
        """Upload and bronze layer service."""
        return UploadService(
            sessions=self.sessions,
            audit=self.audit,
            workspace=self.workspace,
            limits=self.settings.ingestion,
            max_upload_mb=self.settings.max_upload_mb,
            max_company_mb=self.settings.max_company_mb,
        )
