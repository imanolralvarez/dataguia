"""HTTP client the Streamlit UI uses to talk to the API.

The UI never opens DuckDB directly: everything goes through these calls.
"""

import contextlib
import datetime as dt
from typing import Any
from urllib.parse import quote

import httpx
from pydantic import TypeAdapter, ValidationError

from dataguia.advisor import Advice
from dataguia.advisor.explain import Explanation
from dataguia.agent.chat_models import ChatAnswer, ChatRequest, ReadAnswer
from dataguia.agent.models import AgentRun, Recommendation
from dataguia.api.ai import AIStatus, ExplainRequest
from dataguia.api.login import LoginResult, LoginStatus
from dataguia.api.review import UndoStatus
from dataguia.api.schemas import HealthResponse, TablePreview
from dataguia.audit.log import AuditRecord
from dataguia.bi.clients import ClientSummary
from dataguia.modeling.closing import MonthClose
from dataguia.modeling.decisions import (
    DecisionRequest,
    Diagnosis,
    Impact,
    RuleInfo,
    SilverSummary,
    TableDecision,
)
from dataguia.modeling.gold_models import (
    ControlRequest,
    ModelStatus,
    MonthRequest,
    RelationRequest,
)
from dataguia.modeling.review_models import ApplyResult, Review, TableChange
from dataguia.privacy import PersonalColumns
from dataguia.settings import Locale
from dataguia.storage.backup import DeleteResult, RestoreResult
from dataguia.storage.profile import Profile
from dataguia.storage.uploads import TableInfo, UploadResult
from dataguia.storage.warehouse import PublishResult, WarehouseStatus

DEFAULT_TIMEOUT_SECONDS = 5.0
# Reading and diagnosing a large file takes longer than a health check.
WORK_TIMEOUT_SECONDS = 120.0
# A local model can take minutes, and the answer may be asked again.
AI_TIMEOUT_SECONDS = 600.0


class ApiError(Exception):
    """The API rejected the request. The UI translates ``errors.<code>``."""

    def __init__(self, code: str, params: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.params = params or {}


def _error_from(response: httpx.Response) -> ApiError:
    try:
        error = response.json()["error"]
        return ApiError(str(error["code"]), dict(error["params"]))
    except (ValueError, KeyError, TypeError):
        return ApiError("unexpected")


class ApiClient:
    """Thin wrapper around ``httpx`` with typed responses."""

    def __init__(
        self,
        base_url: str,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        transport: httpx.BaseTransport | None = None,
        token: str | None = None,
    ) -> None:
        # The session token goes in every call; without a login there is none.
        headers = {"Authorization": f"Bearer {token}"} if token else None
        self._http = httpx.Client(
            base_url=base_url, timeout=timeout, transport=transport, headers=headers
        )

    # ------------------------------------------------------------ login

    def login_required(self) -> bool:
        """Whether this server asks for a login. Unreachable counts as no: health says why."""
        try:
            response = self._http.get("/auth")
            response.raise_for_status()
            return LoginStatus.model_validate_json(response.content).required
        except (httpx.HTTPError, ValidationError):
            return False

    def login(self, username: str, password: str) -> str:
        """Open a session and return its token."""
        body = {"username": username, "password": password}
        try:
            response = self._http.post("/auth/login", json=body)
        except httpx.HTTPError as exc:
            raise ApiError("unreachable") from exc
        if response.is_error:
            raise _error_from(response)
        try:
            return LoginResult.model_validate_json(response.content).token
        except ValidationError as exc:
            raise ApiError("unexpected") from exc

    def logout(self) -> None:
        """Close this session. If the server can't be reached, it ends by itself."""
        with contextlib.suppress(httpx.HTTPError):
            self._http.post("/auth/logout")

    def health(self) -> HealthResponse | None:
        """Return the API status, or ``None`` if it can't be reached or answers badly."""
        try:
            response = self._http.get("/health")
            response.raise_for_status()
            return HealthResponse.model_validate(response.json())
        except (httpx.HTTPError, ValidationError, ValueError):
            return None

    def _send(
        self,
        method: str,
        company: str,
        *path: str,
        json: object = None,
        content: bytes | None = None,
        headers: dict[str, str] | None = None,
        params: dict[str, str] | None = None,
        timeout: float = WORK_TIMEOUT_SECONDS,
    ) -> httpx.Response:
        # Every part is quoted, so no value can point to another route.
        url = "/".join(["/companies", *(quote(part, safe="") for part in (company, *path))])
        try:
            response = self._http.request(
                method,
                url,
                json=json,
                content=content,
                headers=headers,
                params=params,
                timeout=timeout,
            )
        except httpx.HTTPError as exc:
            raise ApiError("unreachable") from exc
        if response.is_error:
            raise _error_from(response)
        return response

    def _get[T](self, kind: type[T], method: str, company: str, *path: str, **kwargs: Any) -> T:
        response = self._send(method, company, *path, **kwargs)
        try:
            return TypeAdapter(kind).validate_json(response.content)
        except ValidationError as exc:
            raise ApiError("unexpected") from exc

    # ------------------------------------------------------------ files

    def upload(
        self, company: str, filename: str, content: bytes, *, without_people: bool = False
    ) -> UploadResult:
        """Upload a file. ``without_people`` leaves out the columns about people."""
        headers = {"X-Filename": quote(filename, safe="")}
        params = {"without_people": "true"} if without_people else None
        return self._get(
            UploadResult, "POST", company, "files", content=content, headers=headers, params=params
        )

    def list_tables(self, company: str) -> list[TableInfo]:
        """List the bronze tables."""
        return self._get(list[TableInfo], "GET", company, "tables")

    def preview_table(self, company: str, table: str) -> TablePreview:
        """Return the first rows of a table."""
        return self._get(TablePreview, "GET", company, "tables", table, "preview")

    # ------------------------------------------------------------ cleaning

    def diagnose(self, company: str, table: str) -> Diagnosis:
        """Diagnose a table."""
        return self._get(Diagnosis, "GET", company, "tables", table, "diagnosis")

    def preview_fix(
        self, company: str, table: str, finding: str, request: DecisionRequest
    ) -> Impact:
        """Show what a fix would change."""
        path = ("tables", table, "findings", finding, "preview")
        return self._get(Impact, "POST", company, *path, json=request.model_dump(mode="json"))

    def decide(self, company: str, table: str, finding: str, request: DecisionRequest) -> None:
        """Save a decision."""
        path = ("tables", table, "findings", finding, "decision")
        self._send("PUT", company, *path, json=request.model_dump(mode="json"))

    def decide_many(self, company: str, decisions: list[TableDecision]) -> None:
        """Save several decisions: all of them, or none."""
        body = [decision.model_dump(mode="json") for decision in decisions]
        self._send("PUT", company, "decisions", json=body)

    def undo(self, company: str, table: str, finding: str) -> None:
        """Undo a decision."""
        self._send("DELETE", company, "tables", table, "findings", finding, "decision")

    def build_silver(self, company: str, table: str) -> SilverSummary:
        """Apply the approved fixes."""
        return self._get(SilverSummary, "POST", company, "tables", table, "silver")

    def advice(self, company: str) -> Advice:
        """Return how the tables connect and what else to upload."""
        return self._get(Advice, "GET", company, "advice")

    # ------------------------------------------------------------ model

    def model_status(self, company: str) -> ModelStatus:
        """Return the state of the gold layer."""
        return self._get(ModelStatus, "GET", company, "model")

    def decide_relation(self, company: str, request: RelationRequest) -> None:
        """Confirm or reject a connection."""
        body = request.model_dump(mode="json")
        self._send("PUT", company, "model", "relations", json=body)

    def decide_months(self, company: str, request: MonthRequest) -> None:
        """Say whether a newer load replaces the days it shares with an older one."""
        self._send("PUT", company, "model", "months", json=request.model_dump(mode="json"))

    def note_control(self, company: str, month: str, total: float | None) -> None:
        """Write down what the client's register says a month sold, to compare it."""
        request = ControlRequest(month=month, total=total)
        self._send("PUT", company, "model", "control", json=request.model_dump(mode="json"))

    def build_model(self, company: str, stock_date: dt.date | None) -> ModelStatus:
        """Build the gold layer."""
        body = {"stock_date": stock_date.isoformat() if stock_date else None}
        return self._get(ModelStatus, "POST", company, "model", "build", json=body)

    # ------------------------------------------------------------ review

    def review(self, company: str) -> Review:
        """Return everything there is to decide."""
        return self._get(Review, "GET", company, "review")

    def changes(self, company: str, accept_safe: bool = False) -> list[TableChange]:
        """Measure what applying would change."""
        params = {"accept_safe": str(accept_safe).lower()}
        return self._get(list[TableChange], "GET", company, "review", "changes", params=params)

    def apply(
        self,
        company: str,
        token: str,
        stock_date: dt.date | None,
        accept_safe: bool = False,
    ) -> ApplyResult:
        """Create the clean tables and the model with what was approved."""
        body = {
            "token": token,
            "stock_date": stock_date.isoformat() if stock_date else None,
            "accept_safe": accept_safe,
        }
        return self._get(ApplyResult, "POST", company, "apply", json=body)

    def close_month(self, company: str) -> MonthClose:
        """Apply what the client already decided, if nothing new needs a person."""
        return self._get(MonthClose, "POST", company, "close")

    def can_undo(self, company: str) -> bool:
        """Say whether the last apply can be undone."""
        return self._get(UndoStatus, "GET", company, "apply").can_undo

    def undo_apply(self, company: str) -> None:
        """Go back to how things were before the last apply."""
        self._send("DELETE", company, "apply")

    # ------------------------------------------------------------ operator

    def clients(self) -> list[ClientSummary] | None:
        """Every client at a glance, or ``None`` where there is no panel (the demo)."""
        try:
            response = self._http.get("/operator/companies")
            if response.status_code == 404:
                return None
            if response.is_error:
                raise _error_from(response)
            return TypeAdapter(list[ClientSummary]).validate_json(response.content)
        except httpx.HTTPError as exc:
            raise ApiError("unreachable") from exc
        except ValidationError as exc:
            raise ApiError("unexpected") from exc

    # ------------------------------------------------------------ AI

    def ai_status(self) -> AIStatus:
        """Tell whether the AI can be used."""
        try:
            response = self._http.get("/ai")
            if response.is_error:
                raise _error_from(response)
            return AIStatus.model_validate_json(response.content)
        except httpx.HTTPError as exc:
            raise ApiError("unreachable") from exc
        except ValidationError as exc:
            raise ApiError("unexpected") from exc

    def explain(self, company: str, table: str, language: Locale, mask: bool) -> Explanation:
        """Explain a table with AI."""
        request = ExplainRequest(language=language, mask_sensitive=mask)
        return self._get(
            Explanation,
            "POST",
            company,
            "tables",
            table,
            "explanation",
            json=request.model_dump(mode="json"),
            timeout=AI_TIMEOUT_SECONDS,
        )

    def hint(self, company: str, key: str) -> Recommendation:
        """What the file itself suggests about a question. Works without AI."""
        return self._get(Recommendation, "GET", company, "agent", "hint", params={"key": key})

    def chat(self, company: str, question: str, previous: ChatRequest | None) -> ChatAnswer:
        """Ask about the numbers in plain words."""
        body = {
            "question": question,
            "previous": previous.model_dump(mode="json") if previous else None,
        }
        return self._get(
            ChatAnswer, "POST", company, "agent", "chat", json=body, timeout=AI_TIMEOUT_SECONDS
        )

    def chat_request(self, company: str, request: ChatRequest) -> ChatAnswer:
        """Ask one of the suggestions. Works without AI."""
        body = request.model_dump(mode="json")
        return self._get(ChatAnswer, "POST", company, "agent", "chat", "request", json=body)

    def reply(self, company: str, key: str, text: str, language: Locale) -> str:
        """Which answer of a pending question the person means."""
        body = {"key": key, "text": text, "language": language.value}
        return self._get(
            ReadAnswer, "POST", company, "agent", "reply", json=body, timeout=AI_TIMEOUT_SECONDS
        ).choice

    def agent_plan(self, company: str, language: Locale) -> AgentRun:
        """Ask the agent what it would check."""
        body = {"language": language.value}
        path = ("agent", "runs")
        return self._get(AgentRun, "POST", company, *path, json=body, timeout=AI_TIMEOUT_SECONDS)

    def agent_ask(self, company: str, run: str, key: str) -> Recommendation:
        """Let the agent study a question of its plan."""
        path = ("agent", "runs", run, "question")
        return self._get(
            Recommendation, "POST", company, *path, json={"key": key}, timeout=AI_TIMEOUT_SECONDS
        )

    def agent_stop(self, company: str, run: str) -> None:
        """Stop and forget a run of the agent."""
        self._send("DELETE", company, "agent", "runs", run)

    # ------------------------------------------------------------ rules and audit log

    def list_rules(self, company: str) -> list[RuleInfo]:
        """List the remembered decisions."""
        return self._get(list[RuleInfo], "GET", company, "rules")

    def delete_rule(self, company: str, rule: str) -> None:
        """Forget a remembered decision."""
        self._send("DELETE", company, "rules", rule)

    def profile(self, company: str) -> Profile | None:
        """The name and color of the report, if they were saved."""
        return self._get(Profile | None, "GET", company, "profile")  # type: ignore[arg-type]

    def personal_data(self, company: str) -> list[PersonalColumns]:
        """The columns that look like data about people."""
        return self._get(list[PersonalColumns], "GET", company, "personal-data")

    def save_profile(self, company: str, profile: Profile) -> None:
        """Save the name and color of the report."""
        self._send("PUT", company, "profile", json=profile.model_dump())

    def list_audit(self, company: str) -> list[AuditRecord]:
        """Return the audit log."""
        return self._get(list[AuditRecord], "GET", company, "audit")

    def warehouse(self, company: str) -> WarehouseStatus:
        """Return whether the model can be sent to the business database."""
        return self._get(WarehouseStatus, "GET", company, "warehouse")

    def publish_warehouse(self, company: str) -> PublishResult:
        """Send the model to the business database."""
        return self._get(PublishResult, "POST", company, "warehouse")

    def delete_company(self, company: str, confirm: str) -> DeleteResult:
        """Delete the whole company. ``confirm`` must repeat its name."""
        response = self._send("DELETE", company, params={"confirm": confirm})
        return DeleteResult.model_validate(response.json())

    def backup(self, company: str) -> bytes:
        """Return the whole company as a zip."""
        return self._send("GET", company, "backup.zip").content

    def restore(self, company: str, content: bytes) -> RestoreResult:
        """Bring a backup zip back into an empty company."""
        return self._get(RestoreResult, "POST", company, "restore", content=content)

    def audit_sql(self, company: str) -> str:
        """Return the audit log as a SQL script."""
        return self._send("GET", company, "audit.sql").text
