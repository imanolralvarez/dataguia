"""The public demo on Streamlit Community Cloud: ``streamlit run streamlit_app.py``.

Streamlit Cloud runs one process, so the API starts here, in a background thread on
this machine only, and the page talks to it as usual. Demo mode is forced: every
visitor gets a private temporary space, AI and sending to databases stay off.
To run DataGuía for real, use ``iniciar.bat``, ``uv run`` or Docker (see the README).
"""

import faulthandler
import os
import runpy
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
# A native crash (once seen on Windows as 0xC0000005) kills the process silently;
# this writes where every thread was to the log, so the next one can be traced.
faulthandler.enable()
API_PORT = int(os.environ.get("DATAGUIA_DEMO_API_PORT", "8765"))
API_THREAD = "dataguia-api"

# Before anything reads the settings. Forced, not defaults: a demo must stay a demo.
os.environ.update(
    {
        "DATAGUIA_DEMO__ENABLED": "true",
        "DATAGUIA_LLM__PROVIDER": "none",
        "DATAGUIA_API_BASE_URL": f"http://127.0.0.1:{API_PORT}",
        "DATAGUIA_LOCALES_DIR": str(ROOT / "locales"),
    }
)
os.environ.setdefault("DATAGUIA_ENV", "production")
os.environ.setdefault("DATAGUIA_DATA_DIR", str(Path(tempfile.gettempdir()) / "dataguia"))
os.environ.setdefault("DATAGUIA_MAX_UPLOAD_MB", "25")
os.environ.setdefault("DATAGUIA_MAX_COMPANY_MB", "100")
os.environ.setdefault("DATAGUIA_DUCKDB_MEMORY_LIMIT", "512MB")

# Works whether or not the package was installed (Streamlit Cloud installs it with uv).
for folder in (ROOT / "src", ROOT / "ui"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))


def _listening(port: int) -> bool:
    with socket.socket() as probe:
        return probe.connect_ex(("127.0.0.1", port)) == 0


def _newest_file(folder: str | os.PathLike[str]) -> int:
    """When the newest file in it was written: it changes as soon as an update lands."""
    with os.scandir(folder) as entries:
        written = [
            _newest_file(entry) if entry.is_dir() else entry.stat().st_mtime_ns
            for entry in entries
            if entry.name != "__pycache__"
        ]
    return max(written, default=0)


def _drop_old_code() -> None:
    """After an update: stop the API and forget our modules, so everything loads again.

    Streamlit forgets them only if someone has the page open when the update lands, and it
    knows nothing about the API.
    """
    ours = (str(ROOT / "src"), str(ROOT / "ui"))
    for thread in threading.enumerate():
        if thread.name == API_THREAD:
            thread._target.__self__.should_exit = True  # the uvicorn server it is running
            thread.join(timeout=30)
            for name, module in list(sys.modules.items()):
                if str(getattr(module, "__file__", None)).startswith(ours):
                    sys.modules.pop(name, None)


@st.cache_resource(show_spinner="DataGuía")
def start_api(version: int) -> None:
    """Start the API once per version of the code and wait until it answers."""
    _drop_old_code()
    if _listening(API_PORT):
        return
    import uvicorn

    from dataguia.api.main import create_app

    server = uvicorn.Server(
        uvicorn.Config(create_app(), host="127.0.0.1", port=API_PORT, log_level="warning")
    )
    threading.Thread(target=server.run, name=API_THREAD, daemon=True).start()
    for _ in range(300):
        if server.started:
            return
        time.sleep(0.1)
    raise RuntimeError("The API did not start")


# On every click, so it only reads the folder listings.
start_api(max(_newest_file(ROOT / folder) for folder in ("src", "ui", "locales")))

# The page itself, exactly as it runs everywhere else.
runpy.run_path(str(ROOT / "ui" / "app.py"), run_name="__main__")
