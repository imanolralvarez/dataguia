"""FastAPI application. Run with ``uv run uvicorn dataguia.api.main:app``."""

from fastapi import FastAPI

from dataguia import __version__
from dataguia.api import advice, cleaning, files
from dataguia.api.errors import install_error_handlers
from dataguia.api.schemas import HealthResponse
from dataguia.container import Container
from dataguia.settings import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the API. A factory keeps tests isolated from each other."""
    app = FastAPI(title="DataGuía API", version=__version__)
    app.state.container = Container(settings or get_settings())
    install_error_handlers(app)

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        """Tell whether the API is up. Returns no internal details."""
        return HealthResponse(status="ok", version=__version__)

    app.include_router(files.router)
    app.include_router(cleaning.router)
    app.include_router(advice.router)
    return app


app = create_app()
