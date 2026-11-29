"""The Docker smoke test must never touch the user's own containers, data or .env.

Docker itself is not needed here: these tests only read the script and its settings.
"""

import importlib.util
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
OVERRIDE = ROOT / "docker" / "compose.smoke.yml"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("smoke", ROOT / "docker" / "smoke.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["smoke"] = module
    spec.loader.exec_module(module)
    return module


smoke = _load()


def test_every_command_uses_its_own_project() -> None:
    command = smoke.compose("up", "-d")
    assert command[:3] == ["docker", "compose", "-p"]
    assert command[3] == smoke.PROJECT != "dataguia"
    files = [command[i + 1] for i, part in enumerate(command) if part == "-f"]
    assert [Path(f).name for f in files] == ["docker-compose.yml", "compose.smoke.yml"]
    assert command[-2:] == ["up", "-d"]


def test_cleaning_up_only_removes_the_test_project() -> None:
    command = smoke.compose(*smoke.DOWN)
    assert smoke.PROJECT in command
    assert "-v" in command
    assert "--rmi" not in command


def test_it_never_reads_your_env_file() -> None:
    text = OVERRIDE.read_text(encoding="utf-8")
    assert text.count("env_file: !reset []") == 2


def test_it_has_its_own_ports_and_image_and_they_stay_on_this_computer() -> None:
    text = OVERRIDE.read_text(encoding="utf-8")
    ports = re.findall(r'"([\d.]+):(\d+):\d+"', text)
    assert ports == [("127.0.0.1", "18000"), ("127.0.0.1", "18501")]
    assert smoke.API_URL.endswith(":18000")
    assert smoke.UI_URL.endswith(":18501")
    assert text.count("image: dataguia:smoke") == 2


def test_without_docker_it_says_so_and_does_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[list[str]] = []

    def run(command: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        return subprocess.CompletedProcess(command, 1, "", "cannot connect")

    monkeypatch.setattr(smoke.subprocess, "run", run)
    assert smoke.main([]) == smoke.NO_DOCKER
    assert calls == [["docker", "info"]]
    assert "Docker Desktop" in capsys.readouterr().out


def test_the_report_fails_if_one_check_fails() -> None:
    report = smoke.Report()
    report.check("one", ok=True)
    report.check("two", ok=False, detail="why")
    assert not report.ok
    assert "why" in report.text()
    optional = smoke.Report()
    optional.check("ollama", ok=False, optional=True)
    assert optional.ok
