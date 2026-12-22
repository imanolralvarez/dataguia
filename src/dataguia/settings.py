"""Application settings, read from environment variables (prefix ``DATAGUIA_``).

Every value has a safe default for local development. See ``.env.example``
for a documented list. Secrets must never be hard-coded here.
"""

from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from dataguia.advisor.models import AdvisorConfig
from dataguia.agent.models import AgentConfig
from dataguia.ingestion.models import IngestionLimits
from dataguia.llm.config import LLMConfig, ProviderKind
from dataguia.modeling.gold_models import GoldConfig
from dataguia.validation.models import ValidationConfig

# Repository root when running from a source checkout (src/dataguia/settings.py -> repo).
_REPO_ROOT = Path(__file__).resolve().parents[2]


class Environment(StrEnum):
    """Where the app is running."""

    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class Locale(StrEnum):
    """Supported interface languages. Independent from the data's language."""

    ES = "es"
    EN = "en"


class DemoConfig(BaseModel):
    """A public demo: every visitor gets a temporary company of their own."""

    enabled: bool = False
    keep_hours: float = Field(default=2, gt=0, description="Idle time before a demo company goes.")
    sweep_minutes: float = Field(default=10, gt=0, description="How often old ones are looked for.")
    max_total_mb: int = Field(
        default=2000, gt=0, description="All demo companies together: nobody can fill the disk."
    )


class AuthConfig(BaseModel):
    """The operator's single account. Without a password hash there is no login (local use)."""

    username: str = Field(default="operador", min_length=1, max_length=64)
    password_hash: SecretStr | None = Field(
        default=None, description="Made with `python -m dataguia.auth`. Never the password."
    )
    session_hours: float = Field(default=8, gt=0, description="A session ends after this.")
    max_failures: int = Field(default=5, gt=0, description="Wrong passwords before a wait.")
    lockout_minutes: float = Field(default=15, gt=0, description="The wait, and its window.")

    @field_validator("password_hash", mode="before")
    @classmethod
    def _empty_is_none(cls, value: object) -> object:
        # "PASSWORD_HASH=" left empty in .env means no login, not a login nobody can pass.
        return None if value == "" else value

    @property
    def enabled(self) -> bool:
        """Whether every request needs a session."""
        return self.password_hash is not None


class BackupConfig(BaseModel):
    """A backup of every company, once a day. Off without a folder."""

    dir: Path | None = Field(default=None, description="Where each day's folder goes.")
    keep_days: int = Field(default=14, gt=0, description="Older day folders are deleted.")


class PrivacyConfig(BaseModel):
    """Who answers for the data, shown in the privacy notice, and how long it is kept."""

    responsible: str | None = Field(default=None, max_length=120)
    contact: str | None = Field(default=None, max_length=120, description="Email or phone.")
    stale_days: int = Field(
        default=31, gt=0, description="Days without a new file before a client is flagged."
    )
    delete_days: int = Field(
        default=15, gt=0, description="Days the signed agreement gives to delete it all at the end."
    )


class Settings(BaseSettings):
    """Typed configuration for the API and the UI."""

    model_config = SettingsConfigDict(
        env_prefix="DATAGUIA_",
        env_nested_delimiter="__",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # A configuration error must not print a key.
        hide_input_in_errors=True,
    )

    env: Environment = Environment.DEVELOPMENT
    data_dir: Path = Field(
        default=_REPO_ROOT / "data",
        description="Private folder for company workspaces. Never inside a public folder.",
    )
    locales_dir: Path = Field(
        default=_REPO_ROOT / "locales",
        description="Folder that holds es.json and en.json.",
    )
    default_locale: Locale = Locale.ES
    currency_symbol: str = Field(
        default="B/.",
        max_length=8,
        description="Symbol shown before money. Not tied to the language.",
    )
    api_base_url: str = Field(
        default="http://127.0.0.1:8000",
        description="URL the Streamlit UI uses to reach the API.",
    )
    log_level: str = "INFO"
    metadata_url: SecretStr | None = Field(
        default=None,
        description="SQLAlchemy URL (it may carry a password). Defaults to SQLite in data_dir.",
    )
    warehouse_url: SecretStr | None = Field(
        default=None,
        description="The business's own Postgres, where the model can be sent. Optional.",
    )

    @field_validator("warehouse_url")
    @classmethod
    def _only_postgres(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and not value.get_secret_value().startswith("postgresql"):
            raise ValueError("the model can only be sent to Postgres")
        return value

    max_upload_mb: int = Field(default=25, gt=0, description="Size limit per file.")
    max_company_mb: int = Field(default=500, gt=0, description="Storage limit per company.")
    ingestion: IngestionLimits = IngestionLimits()
    duckdb_memory_limit: str = "1GB"
    validation: ValidationConfig = ValidationConfig()
    advisor: AdvisorConfig = AdvisorConfig()
    llm: LLMConfig = LLMConfig()
    gold: GoldConfig = GoldConfig()
    agent: AgentConfig = AgentConfig()
    query_timeout_seconds: float = Field(default=30, gt=0)
    query_max_rows: int = Field(default=10_000, gt=0)
    rule_similarity: float = Field(
        default=0.8,
        gt=0,
        le=1,
        description="Share of equal columns for two files to count as similar.",
    )
    demo: DemoConfig = DemoConfig()
    auth: AuthConfig = AuthConfig()
    backup: BackupConfig = BackupConfig()
    privacy: PrivacyConfig = PrivacyConfig()

    @model_validator(mode="after")
    def _demo_keeps_data_inside(self) -> "Settings":
        """Strangers upload to a demo: nothing of theirs may leave the server."""
        if self.demo.enabled and self.llm.provider is not ProviderKind.NONE:
            raise ValueError("the public demo runs without AI")
        if self.demo.enabled and self.warehouse_url is not None:
            raise ValueError("the public demo can't send models to a database")
        return self

    @model_validator(mode="after")
    def _production_needs_login(self) -> "Settings":
        """A server must never start open by mistake. The demo has its own limits."""
        if self.env is Environment.PRODUCTION and not self.demo.enabled and not self.auth.enabled:
            raise ValueError("production needs DATAGUIA_AUTH__PASSWORD_HASH")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings instance."""
    return Settings()
