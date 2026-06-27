from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "sift-agent" / "src"))

import pytest

DATA = Path(__file__).resolve().parents[1] / "skills" / "sift-agent" / "src" / "sift" / "data" / "settings.yml"


@pytest.fixture(autouse=True)
def _isolate_state(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.delenv("SEARXNG_SETTINGS_PATH", raising=False)
    yield


@pytest.fixture
def bundled_settings() -> Path:
    return DATA
