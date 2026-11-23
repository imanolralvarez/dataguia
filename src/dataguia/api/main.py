"""FastAPI application. Run with ``uv run uvicorn dataguia.api.main:app``."""

from fastapi import FastAPI

from dataguia import __version__
from dataguia.api.schemas import HealthResponse


def create_app() -> FastAPI:
    """Build the API. A factory keeps tests isolated from each other."""
    app = FastAPI(title="DataGuía API", version=__version__)

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        """Tell whether the API is up. Returns no internal details."""
        return HealthResponse(status="ok", version=__version__)

    return app


app = create_app()
