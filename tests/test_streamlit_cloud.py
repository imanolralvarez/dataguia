"""The Streamlit Community Cloud entry: one process, the API inside, demo mode forced."""

import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from dataguia.api.client import ApiClient
from dataguia.settings import get_settings
from dataguia.storage.demo import is_demo

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "streamlit_app.py"

VISITS = """
import json, os, threading, urllib.request
from pathlib import Path
from streamlit.testing.v1 import AppTest

def visit():
    page = AppTest.from_file(str(Path("streamlit_app.py").resolve())).run(timeout=90)
    assert not page.exception, page.exception
    footer = next(caption.value for caption in page.caption if "DataGu" in caption.value)
    with urllib.request.urlopen(os.environ["DATAGUIA_API_BASE_URL"] + "/health") as answer:
        api = json.load(answer)["version"]
    threads = [t.ident for t in threading.enumerate() if t.name.startswith("dataguia-api")]
    return "9.9.9" in footer, api == "9.9.9", threads

first = visit()
again = visit()
Path("src/dataguia/__init__.py").write_text('__version__ = "9.9.9"')
# Git leaves this behind when an update removes a whole package.
Path("src/dataguia/gone/__pycache__").mkdir(parents=True)
after = visit()
print(json.dumps([first, again, after]))
"""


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


def test_a_running_demo_takes_an_update_on_the_next_visit(tmp_path: Path) -> None:
    """Nobody has the page open when the new code lands, so Streamlit reloads nothing itself."""
    for folder in ("src", "ui", "locales"):
        ignore = shutil.ignore_patterns("__pycache__")
        shutil.copytree(ROOT / folder, tmp_path / folder, ignore=ignore)
    shutil.copy(ENTRY, tmp_path)
    environment = os.environ | {
        "DATAGUIA_DEMO_API_PORT": str(_free_port()),
        "DATAGUIA_DATA_DIR": str(tmp_path / "data"),
        "PYTHONUTF8": "1",
    }
    # As in the cloud: Python leaves its .pyc files next to the code, and they aren't an update.
    environment.pop("PYTHONDONTWRITEBYTECODE", None)
    # In a process of its own: the update replaces modules that the other tests are using.
    visits = subprocess.run(
        [sys.executable, "-c", VISITS],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        encoding="utf-8",
        timeout=180,
        check=False,
    )
    assert visits.returncode == 0, visits.stderr[-3000:]
    first, again, after = json.loads(visits.stdout.splitlines()[-1])
    assert first[:2] == again[:2] == [False, False]
    # Without an update the API stays up; with one, only the new API is left.
    assert first[2] == again[2]
    assert after[:2] == [True, True]
    assert len(after[2]) == 1
    assert after[2] != first[2]
