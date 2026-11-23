"""HTTP client the Streamlit UI uses to talk to the API.

The UI never opens DuckDB directly: everything goes through these calls.
"""

import httpx
from pydantic import ValidationError

from dataguia.api.schemas import HealthResponse

DEFAULT_TIMEOUT_SECONDS = 5.0


class ApiClient:
    """Thin wrapper around ``httpx`` with typed responses."""

    def __init__(
        self,
        base_url: str,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._http = httpx.Client(base_url=base_url, timeout=timeout, transport=transport)

    def health(self) -> HealthResponse | None:
        """Return the API status, or ``None`` if it can't be reached or answers badly."""
        try:
            response = self._http.get("/health")
            response.raise_for_status()
            return HealthResponse.model_validate(response.json())
        except (httpx.HTTPError, ValidationError, ValueError):
            return None
