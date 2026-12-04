"""FastAPI application. Run with ``uv run uvicorn dataguia.api.main:app``."""

from fastapi import FastAPI

from dataguia import __version__
from dataguia.api import advice, agent, ai, cleaning, files, model, review
from dataguia.api.errors import install_error_handlers
from dataguia.api.schemas import HealthResponse
from dataguia.container import Container
from dataguia.llm import LLMProvider
from dataguia.settings import Settings, get_settings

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
TAGS = [
    {"name": "files", "description": "Upload spreadsheets and look at what was read."},
    {"name": "cleaning", "description": "Findings of each table and the decisions about them."},
    {"name": "review", "description": "Everything to decide at once, apply and undo."},
    {"name": "model", "description": "The star model: metrics, charts, quality tests, dictionary."},
    {"name": "advisor", "description": "How tables connect and what else is worth uploading."},
    {"name": "ai", "description": "Optional AI: status and plain-language explanations."},
    {"name": "agent", "description": "The agent that studies questions and recommends answers."},
    {"name": "system", "description": "Health of the service."},
]


def create_app(settings: Settings | None = None, llm: LLMProvider | None = None) -> FastAPI:
    """Build the API. A factory keeps tests isolated from each other."""
    app = FastAPI(
        title="DataGuía API",
        version=__version__,
        summary="Upload a business's spreadsheets, approve the fixes and get trustworthy numbers.",
        description=DESCRIPTION,
        license_info={"name": "MIT", "url": f"{REPOSITORY}/blob/main/LICENSE"},
        contact={"name": "DataGuía", "url": REPOSITORY},
        openapi_tags=TAGS,
    )
    app.state.container = Container(settings or get_settings(), llm=llm)
    install_error_handlers(app)

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        """Tell whether the API is up. Returns no internal details."""
        return HealthResponse(status="ok", version=__version__)

    app.include_router(files.router)
    app.include_router(cleaning.router)
    app.include_router(advice.router)
    app.include_router(ai.router)
    app.include_router(model.router)
    app.include_router(review.router)
    app.include_router(agent.router)
    return app


app = create_app()
