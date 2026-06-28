"""Core on-disk cache tests (reusable by both the `search` tool and any
future MCP-side cache commands)."""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from sift_agent import cache


@pytest.fixture
def xdg(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    return tmp_path


def test_make_key_stable():
    k1 = cache.make_key("p", {"q": "x", "n": 1})
    k2 = cache.make_key("p", {"n": 1, "q": "x"})
    assert k1 == k2
    assert cache.make_key("other", {"q": "x", "n": 1}) != k1


def test_hit_and_miss(xdg):
    k = cache.make_key("search", {"q": "x"})
    assert cache.get("search", k, ttl=0) is None
    cache.set("search", k, {"results": [1, 2]})
    assert cache.get("search", k, ttl=0) == {"results": [1, 2]}


def test_ttl_expiry(xdg):
    k = cache.make_key("search", {"q": "x"})
    cache.set("search", k, {"ok": True})
    p = xdg / "sift_agent" / "search" / f"{k}.json"
    # make it stale
    old = time.time() - 100
    os.utime(p, (old, old))
    assert cache.get("search", k, ttl=10) is None
    # but ttl=0 means never expire
    assert cache.get("search", k, ttl=0) == {"ok": True}


def test_clear_and_stats(xdg):
    cache.set("search", cache.make_key("search", {"q": "a"}), {"ok": True})
    cache.set("fetch", cache.make_key("fetch", {"u": "u"}), {"ok": True})
    s = cache.stats()
    assert s.entries == 2
    assert s.bytes > 0
    n = cache.clear()
    assert n == 2
    assert cache.stats().entries == 0
