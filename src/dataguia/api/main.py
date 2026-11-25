"""FastAPI application. Run with ``uv run uvicorn dataguia.api.main:app``."""

from fastapi import FastAPI

from dataguia import __version__
from dataguia.api import advice, agent, ai, cleaning, files, model, review
from dataguia.api.errors import install_error_handlers
from dataguia.api.schemas import HealthResponse
from dataguia.container import Container
from dataguia.llm import LLMProvider
from dataguia.settings import Settings, get_settings


def create_app(settings: Settings | None = None, llm: LLMProvider | None = None) -> FastAPI:
    """Build the API. A factory keeps tests isolated from each other."""
    app = FastAPI(title="DataGuía API", version=__version__)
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
