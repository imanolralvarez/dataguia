"""FastAPI application. Run with ``uv run uvicorn dataguia.api.main:app``."""

import datetime as dt
import logging
import threading
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.base import RequestResponseEndpoint

from dataguia import __version__
from dataguia.api import (
    advice,
    agent,
    ai,
    cleaning,
    files,
    login,
    model,
    operator,
    profile,
    review,
)
from dataguia.api.errors import error_response, install_error_handlers
from dataguia.api.login import bearer_token, login_required
from dataguia.api.schemas import HealthResponse
from dataguia.container import Container
from dataguia.llm import LLMProvider
from dataguia.settings import Settings, get_settings

logger = logging.getLogger(__name__)
REPOSITORY = "https://github.com/imanolralvarez/dataguia"
DESCRIPTION = """
Every route works on one company at a time (`/companies/{company_id}/...`), and no route
returns another company's data.

The usual flow: **upload** a file, **review** what was found, answer the questions,
**apply** (which builds the clean copy and the star model) and read the **model**.

Rules that hold for every route:

- The original file is never changed: work happens on copies.
- Nothing changes without an explicit decision, and everything goes in the audit log.
- AI only proposes or recommends. Every query it suggests goes through the SQL Guard.
"""
# Every answer: not to be cached, framed or sniffed. The API serves no pages, except
# its own documentation, which loads its scripts from a CDN.
SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}
API_CSP = "default-src 'none'; frame-ancestors 'none'"
DOC_PATHS = ("/docs", "/redoc", "/openapi.json")
# How often the API looks for a missing day of backups.
NIGHTLY_CHECK = dt.timedelta(hours=1)
# The only routes open without a session: is it alive, does it ask for a login, log in.
OPEN_PATHS = ("/health", "/auth", "/auth/login", *DOC_PATHS)

TAGS = [
    {"name": "files", "description": "Upload spreadsheets and look at what was read."},
    {"name": "cleaning", "description": "Findings of each table and the decisions about them."},
    {"name": "review", "description": "Everything to decide at once, apply and undo."},
    {"name": "model", "description": "The star model: metrics, charts, quality tests, dictionary."},
    {"name": "advisor", "description": "How tables connect and what else is worth uploading."},
    {"name": "ai", "description": "Optional AI: status and plain-language explanations."},
    {"name": "agent", "description": "The agent that studies questions and recommends answers."},
    {"name": "auth", "description": "The operator's login, when the server asks for one."},
    {"name": "system", "description": "Health of the service."},
]


def configure_logging(level: str) -> None:
    """Our own messages go to the console at ``DATAGUIA_LOG_LEVEL``; uvicorn keeps its own."""
    root = logging.getLogger("dataguia")
    root.setLevel(level.upper())
    if not root.handlers:  # create_app runs many times in tests: one handler only.
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)


def create_app(settings: Settings | None = None, llm: LLMProvider | None = None) -> FastAPI:
    """Build the API. A factory keeps tests isolated from each other."""
    container = Container(settings or get_settings(), llm=llm)
    configure_logging(container.settings.log_level)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        """In the public demo, idle companies are swept in the background."""
        demo = container.settings.demo
        stop = threading.Event()
        if demo.enabled:
            container.demo_sweeper.sweep()
            period = dt.timedelta(minutes=demo.sweep_minutes)
            threading.Thread(
                target=container.demo_sweeper.run_every, args=(period, stop), daemon=True
            ).start()
        nightly = container.nightly_backup
        if nightly is not None and not demo.enabled:
            # The first check runs at once, in the thread, so the API starts without waiting.
            def backups() -> None:
                nightly.run_once()
                nightly.run_every(NIGHTLY_CHECK, stop)

            threading.Thread(target=backups, daemon=True).start()
        yield
        stop.set()

    app = FastAPI(
        lifespan=lifespan,
        title="DataGuía API",
        version=__version__,
        summary="Upload a business's spreadsheets, approve the fixes and get trustworthy numbers.",
        description=DESCRIPTION,
        license_info={"name": "MIT", "url": f"{REPOSITORY}/blob/main/LICENSE"},
        contact={"name": "DataGuía", "url": REPOSITORY},
        openapi_tags=TAGS,
    )
    app.state.container = container
    install_error_handlers(app)

    @app.middleware("http")
    async def require_session(request: Request, call_next: RequestResponseEndpoint) -> Response:
        """With a login, every route but the open ones needs a live session (401)."""
        if login_required(container) and request.url.path not in OPEN_PATHS:
            token = bearer_token(request)
            user = container.auth.user_for(token) if token else None
            if user is None:
                return error_response(401, "unauthorized")
            request.state.user = user
        return await call_next(request)

    @app.middleware("http")
    async def security_headers(request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        if not request.url.path.startswith(DOC_PATHS):
            response.headers["Content-Security-Policy"] = API_CSP
        return response

    @app.middleware("http")
    async def log_requests(request: Request, call_next: RequestResponseEndpoint) -> Response:
        """One line per request: method, path, status and time. Never bodies or queries."""
        start = time.perf_counter()
        response = await call_next(request)
        elapsed = (time.perf_counter() - start) * 1000
        logger.info(
            "%s %s %s %.0fms", request.method, request.url.path, response.status_code, elapsed
        )
        return response

    @app.get(
        "/health",
        response_model=HealthResponse,
        tags=["system"],
        responses={503: {"model": HealthResponse, "description": "The metadata database fails."}},
    )
    def health(response: Response) -> HealthResponse:
        """Tell whether the API and its metadata database work. No internal details."""
        try:
            with container.sessions() as session:
                session.execute(text("SELECT 1"))
        except SQLAlchemyError:
            logger.exception("The metadata database can't be reached")
            response.status_code = 503
            return HealthResponse(status="unavailable", version=__version__)
        return HealthResponse(status="ok", version=__version__)

    app.include_router(login.router)
    app.include_router(files.router)
    app.include_router(cleaning.router)
    app.include_router(advice.router)
    app.include_router(ai.router)
    app.include_router(model.router)
    app.include_router(review.router)
    app.include_router(agent.router)
    app.include_router(profile.router)
    app.include_router(operator.router)
    return app


app = create_app()
