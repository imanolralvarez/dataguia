"""Turn known errors into ``{"error": {"code", "params"}}``. The UI translates the code."""

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from dataguia.agent.models import AgentLimitError
from dataguia.auth import LoginLockedError
from dataguia.ingestion import IngestionError, IngestionErrorCode
from dataguia.llm import LLMError
from dataguia.modeling.decisions import InvalidDecisionError
from dataguia.modeling.gold_models import ModelNotReadyError
from dataguia.modeling.review_models import NothingToUndoError, ReviewChangedError
from dataguia.sql_guard import GuardError
from dataguia.storage.backup import DeleteNotConfirmedError, RestoreError
from dataguia.storage.metadata import NotFoundError
from dataguia.storage.warehouse import WarehouseError, WarehouseNotConfiguredError
from dataguia.storage.workspace import InvalidCompanyIdError

_STATUS = {IngestionErrorCode.TOO_LARGE: 413, IngestionErrorCode.DEMO_FULL: 503}
_RESTORE_STATUS = {
    "restore_not_empty": 409,
    "restore_ids_taken": 409,
    "restore_too_large": 413,
    "restore_demo": 403,
}


def error_response(status: int, code: str, **params: str | int) -> JSONResponse:
    """Build the JSON body every error uses."""
    return JSONResponse({"error": {"code": code, "params": params}}, status_code=status)


def install_error_handlers(app: FastAPI) -> None:
    """Register the handlers in the app."""

    @app.exception_handler(RequestValidationError)
    def invalid_request(_: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI's own answer repeats the input, and a NaN can't be written as JSON.
        errors = [{k: v for k, v in error.items() if k != "input"} for error in exc.errors()]
        return JSONResponse({"detail": jsonable_encoder(errors)}, status_code=422)

    @app.exception_handler(IngestionError)
    def ingestion_error(_: Request, exc: IngestionError) -> JSONResponse:
        return error_response(_STATUS.get(exc.code, 422), exc.code.value, **exc.params)

    @app.exception_handler(DeleteNotConfirmedError)
    def not_confirmed(_: Request, __: DeleteNotConfirmedError) -> JSONResponse:
        return error_response(422, "delete_not_confirmed")

    @app.exception_handler(RestoreError)
    def restore_error(_: Request, exc: RestoreError) -> JSONResponse:
        return error_response(_RESTORE_STATUS.get(exc.code, 422), exc.code)

    @app.exception_handler(WarehouseNotConfiguredError)
    def no_warehouse(_: Request, __: WarehouseNotConfiguredError) -> JSONResponse:
        return error_response(409, "warehouse_not_configured")

    @app.exception_handler(WarehouseError)
    def warehouse_error(_: Request, exc: WarehouseError) -> JSONResponse:
        return error_response(502, exc.code)

    @app.exception_handler(InvalidCompanyIdError)
    def invalid_company(_: Request, __: InvalidCompanyIdError) -> JSONResponse:
        return error_response(422, "invalid_company")

    @app.exception_handler(NotFoundError)
    def not_found(_: Request, __: NotFoundError) -> JSONResponse:
        return error_response(404, "not_found")

    @app.exception_handler(GuardError)
    def guard_error(_: Request, exc: GuardError) -> JSONResponse:
        return error_response(422, f"sql_{exc.code.value}")

    @app.exception_handler(LLMError)
    def llm_error(_: Request, exc: LLMError) -> JSONResponse:
        return error_response(503, f"ai_{exc.code.value}")

    @app.exception_handler(ModelNotReadyError)
    def not_ready(_: Request, __: ModelNotReadyError) -> JSONResponse:
        return error_response(409, "model_not_ready")

    @app.exception_handler(ReviewChangedError)
    def review_changed(_: Request, __: ReviewChangedError) -> JSONResponse:
        return error_response(409, "review_changed")

    @app.exception_handler(NothingToUndoError)
    def nothing_to_undo(_: Request, __: NothingToUndoError) -> JSONResponse:
        return error_response(409, "nothing_to_undo")

    @app.exception_handler(LoginLockedError)
    def login_locked(_: Request, exc: LoginLockedError) -> JSONResponse:
        return error_response(429, "login_locked", minutes=exc.minutes)

    @app.exception_handler(AgentLimitError)
    def agent_limit(_: Request, __: AgentLimitError) -> JSONResponse:
        return error_response(409, "agent_limit")

    @app.exception_handler(InvalidDecisionError)
    def invalid_decision(_: Request, exc: InvalidDecisionError) -> JSONResponse:
        return error_response(422, exc.code)
