"""Shared test helpers."""

import os
from pathlib import Path

import pytest

from dataguia.settings import Settings, get_settings


@pytest.fixture
def fixtures_dir() -> Path:
    return Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(autouse=True)
def default_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never depend on the developer's own .env file or environment."""
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    for name in list(os.environ):
        if name.startswith("DATAGUIA_"):
            monkeypatch.delenv(name)
    get_settings.cache_clear()
