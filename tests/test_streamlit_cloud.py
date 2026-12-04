"""The Streamlit Community Cloud entry: one process, the API inside, demo mode forced."""

import socket
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from dataguia.api.client import ApiClient
from dataguia.settings import get_settings
from dataguia.storage.demo import is_demo

ENTRY = Path(__file__).resolve().parents[1] / "streamlit_app.py"


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def test_the_cloud_entry_starts_the_api_and_forces_the_demo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    port = _free_port()
    # Set first, so the test gives them back as they were; the entry overwrites some.
    for name, value in {
        "DATAGUIA_DEMO_API_PORT": str(port),
        "DATAGUIA_DATA_DIR": str(tmp_path),
        "DATAGUIA_DEMO__ENABLED": "false",
        "DATAGUIA_LLM__PROVIDER": "ollama",
        "DATAGUIA_API_BASE_URL": "http://127.0.0.1:9",
        "DATAGUIA_LOCALES_DIR": str(tmp_path),
        "DATAGUIA_ENV": "test",
        "DATAGUIA_MAX_UPLOAD_MB": "25",
        "DATAGUIA_MAX_COMPANY_MB": "500",
        "DATAGUIA_DUCKDB_MEMORY_LIMIT": "1GB",
    }.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    try:
        app = AppTest.from_file(str(ENTRY)).run(timeout=60)
        assert not app.exception
        settings = get_settings()
        # Whatever the environment said, a public demo stays a demo.
        assert settings.demo.enabled
        assert settings.llm.provider == "none"
        company = app.session_state["demo_company"]
        assert is_demo(company)
        assert ApiClient(f"http://127.0.0.1:{port}").list_tables(company) == []
    finally:
        get_settings.cache_clear()
