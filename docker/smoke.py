"""Smoke test of the whole app inside Docker, with test data only.

    uv run python docker/smoke.py           # build, try everything, clean up
    uv run python docker/smoke.py --keep    # leave it running to look at it

It runs its own Compose project ("dataguia-smoke") with its own ports, volume and
image tag, and never reads your .env. Cleaning up removes only that project.
Docker must already be running: this script never starts Docker Desktop.
"""

import argparse
import datetime as dt
import os
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "dataguia-smoke"
API_URL = "http://127.0.0.1:18000"
UI_URL = "http://127.0.0.1:18501"
FIXTURE = ROOT / "tests" / "fixtures" / "abarroteria_realista.xlsx"
COMPANY = "mi-empresa"
NET_SALES = "B/. 2,035.50"
MAX_ACTIONS = 8
DOWN = ("down", "-v", "--remove-orphans")
WAIT_SECONDS = 180
UI_TIMEOUT = 180
NO_DOCKER = 2


def compose(*args: str) -> list[str]:
    """A Compose command that only ever acts on the smoke project."""
    files = [ROOT / "docker-compose.yml", ROOT / "docker" / "compose.smoke.yml"]
    return [
        "docker",
        "compose",
        "-p",
        PROJECT,
        *(part for path in files for part in ("-f", str(path))),
        *args,
    ]


def _run(command: list[str], timeout: float = 600) -> subprocess.CompletedProcess[str]:
    # Fixed commands built here, never from user input.
    return subprocess.run(  # noqa: S603
        command, capture_output=True, text=True, timeout=timeout, check=False
    )


@dataclass
class Report:
    """Every check, with whether it passed. Optional ones don't fail the run."""

    lines: list[tuple[str, bool, bool, str]] = field(default_factory=list)

    def check(self, name: str, *, ok: bool, detail: str = "", optional: bool = False) -> bool:
        self.lines.append((name, ok, optional, detail))
        mark = "OK  " if ok else ("SKIP" if optional else "FAIL")
        print(f"[{mark}] {name}" + (f" - {detail}" if detail else ""), flush=True)
        return ok

    @property
    def ok(self) -> bool:
        return all(ok or optional for _, ok, optional, _ in self.lines)

    def text(self) -> str:
        return "\n".join(
            f"{'OK' if ok else 'SKIP' if optional else 'FAIL'}: {name} {detail}".rstrip()
            for name, ok, optional, detail in self.lines
        )


def _answers(url: str) -> bool:
    try:
        # Only our own fixed local addresses.
        with urllib.request.urlopen(url, timeout=3) as response:  # noqa: S310
            return bool(response.status == 200)
    except OSError:
        return False


def _wait_for(url: str, seconds: float = WAIT_SECONDS) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if _answers(url):
            return True
        time.sleep(1)
    return False


def _in_container(service: str, code: str) -> subprocess.CompletedProcess[str]:
    return _run(compose("exec", "-T", service, "python", "-c", code), timeout=60)


def _shell(script: str) -> subprocess.CompletedProcess[str]:
    return _run(compose("exec", "-T", "api", "sh", "-c", script), timeout=60)


def _last_line(text: str) -> str:
    lines = text.strip().splitlines()
    return lines[-1] if lines else ""


def _reach(url: str) -> str:
    return f"import urllib.request; urllib.request.urlopen('{url}', timeout=5)"


# ---------------------------------------------------------------- checks


def check_image(report: Report) -> None:
    """Unprivileged user, no secrets inside, and only the data folder is writable."""
    uid = _run(compose("exec", "-T", "api", "id", "-u")).stdout.strip()
    report.check("runs without root", ok=uid not in ("", "0"), detail=f"uid {uid}")
    found = _shell("find /app /home -name '.env*' 2>/dev/null; ls /app").stdout.split()
    env_files = [name for name in found if ".env" in name]
    report.check("no .env inside the image", ok=not env_files, detail=" ".join(env_files))
    report.check("no tests or docs inside the image", ok=not {"tests", "docs"} & set(found))
    assets = set(_shell("ls /app/ui/assets").stdout.split())
    needed = {"logo.svg", "icon.svg", "ejemplo_abarroteria.xlsx"}
    missing = " ".join(sorted(needed - assets))
    report.check("logo and sample data inside", ok=not missing, detail=missing)
    writes = _shell("touch /app/data/.w && rm /app/data/.w && ! touch /app/x 2>/dev/null")
    report.check("can write only in /app/data", ok=writes.returncode == 0)


def check_network(report: Report, *, ollama: bool) -> None:
    """The interface reaches the API, and the API reaches Ollama on this computer."""
    ui_to_api = _in_container("ui", _reach("http://api:8000/health"))
    report.check("the interface reaches the API", ok=ui_to_api.returncode == 0)
    report.check("the interface answers", ok=_answers(f"{UI_URL}/_stcore/health"))
    if not ollama:
        report.check("the API reaches Ollama", ok=False, optional=True, detail="skipped")
        return
    to_ollama = _in_container("api", _reach("http://host.docker.internal:11434/api/tags"))
    report.check(
        "the API reaches Ollama on this computer",
        ok=to_ollama.returncode == 0,
        optional=True,
        detail="" if to_ollama.returncode == 0 else "Ollama is off or not reachable",
    )


def check_flow(report: Report) -> None:
    """The real interface code, against the API in Docker: upload to numbers."""
    os.environ["DATAGUIA_API_BASE_URL"] = API_URL
    # Running the interface outside "streamlit run" warns on every click; it's expected.
    os.environ.setdefault("STREAMLIT_LOGGER_LEVEL", "error")
    # Imported here: they are only needed once Docker is up.
    from streamlit.testing.v1 import AppTest
    from streamlit.util import calc_hash

    from dataguia.api.client import ApiClient
    from dataguia.i18n import get_translator
    from dataguia.settings import Locale, get_settings

    get_settings.cache_clear()
    client = ApiClient(API_URL)
    net_sales = get_translator().t("metrics.net_sales.name", Locale.ES)

    def fresh() -> "AppTest":
        return AppTest.from_file(str(ROOT / "ui" / "app.py"))

    def run(app: "AppTest") -> "AppTest":
        app.sidebar.selectbox[0].select_index(list(Locale).index(Locale.ES))
        app.run(timeout=UI_TIMEOUT)
        if app.exception:
            raise RuntimeError(app.exception[0].message)
        return app

    def numbers(app: "AppTest | None" = None) -> str | None:
        app = app or run(fresh().run(timeout=UI_TIMEOUT))
        app._page_hash = calc_hash("numbers")
        metrics = {m.label: m.value for m in run(app).metric}
        return metrics.get(net_sales)

    app = fresh().run(timeout=UI_TIMEOUT)
    seconds: list[float] = []
    app.file_uploader[0].set_value([(FIXTURE.name, FIXTURE.read_bytes(), "")])
    actions = 1
    run(app)
    # The first answer to each question, then the approval, like a shop owner would.
    while actions < MAX_ACTIONS:
        keys = [button.key for button in app.button if button.key]
        key = next((k for k in keys if k == "approve" or k.startswith("answer_")), None)
        if key is None:
            break
        start = time.perf_counter()
        app.button(key=key).click()
        run(app)
        seconds.append(time.perf_counter() - start)
        actions += 1
    shown = {m.label: m.value for m in app.metric}.get(net_sales)
    report.check(
        f"upload to numbers in {actions} actions",
        ok=actions <= MAX_ACTIONS and shown == NET_SALES,
        detail=f"net sales {shown}; clicks {', '.join(f'{s:.1f}s' for s in seconds)}",
    )

    report.check("can undo", ok=client.can_undo(COMPANY))
    app.button(key="undo_apply").click()
    run(app)
    report.check(
        "undo leaves no numbers",
        ok=not client.can_undo(COMPANY) and client.model_status(COMPANY).current is None,
    )
    review = client.review(COMPANY)
    client.apply(COMPANY, review.token, dt.date.today())
    report.check("apply again", ok=numbers() == NET_SALES)


def check_restart(report: Report) -> None:
    """After restarting the containers, everything is still there."""
    restarted = _run(compose("restart"), timeout=180).returncode == 0
    up = restarted and _wait_for(f"{API_URL}/health") and _wait_for(f"{UI_URL}/_stcore/health")
    report.check("restart", ok=up)
    if not up:
        return
    from dataguia.api.client import ApiClient

    client = ApiClient(API_URL)
    status = client.model_status(COMPANY)
    audit = client.list_audit(COMPANY)
    report.check(
        "after restarting, the numbers and the log are still there",
        ok=status.current is not None and len(audit) > 0 and client.can_undo(COMPANY),
        detail=f"{len(audit)} log entries",
    )


# ---------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--keep", action="store_true", help="leave the containers running")
    parser.add_argument("--no-ollama", action="store_true", help="don't look for Ollama")
    args = parser.parse_args(argv)

    if _run(["docker", "info"], timeout=30).returncode != 0:
        print("Docker is not running. Start Docker Desktop and try again.")
        return NO_DOCKER

    report = Report()
    try:
        start = time.perf_counter()
        built = _run(compose("up", "-d", "--build"), timeout=1800)
        if not report.check(
            "build and start",
            ok=built.returncode == 0,
            detail=f"{time.perf_counter() - start:.0f}s"
            if built.returncode == 0
            else _last_line(built.stderr),
        ):
            return 1
        up = _wait_for(f"{API_URL}/health") and _wait_for(f"{UI_URL}/_stcore/health")
        if not report.check("the API and the interface answer", ok=up):
            return 1
        check_image(report)
        check_network(report, ollama=not args.no_ollama)
        try:
            check_flow(report)
            check_restart(report)
        except Exception as exc:  # noqa: BLE001 - any failure here is a failed smoke test
            report.check("flow", ok=False, detail=f"{type(exc).__name__}: {exc}")
    finally:
        if args.keep:
            print(f"Still running: {UI_URL} and {API_URL}. Remove with:")
            print(" ".join(compose(*DOWN)))
        else:
            _run(compose(*DOWN), timeout=300)
    print("\nAll good." if report.ok else "\nSomething failed.")
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
