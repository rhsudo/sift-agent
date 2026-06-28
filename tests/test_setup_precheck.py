"""Browser precheck + `setup` command tests.

The precheck must:
- Pass when Chromium is present.
- Fail loud (write remediation to stderr, non-zero exit equivalent, NO
  stdout noise) when absent.

The `setup` command must be safe to re-run.
"""
from __future__ import annotations

import io
import subprocess
import sys

import pytest

from sift_agent import mcp_server


def test_precheck_passes_when_chromium_present(monkeypatch):
    """If `_is_chromium_installed` says True, precheck returns True and
    writes nothing to stderr or stdout."""
    monkeypatch.setattr(mcp_server, "_is_chromium_installed", lambda: True)
    stderr = io.StringIO()
    stdout = io.StringIO()
    monkeypatch.setattr(sys, "stderr", stderr)
    monkeypatch.setattr(sys, "stdout", stdout)
    assert mcp_server.precheck_browser() is True
    assert stderr.getvalue() == ""
    assert stdout.getvalue() == ""


def test_precheck_fails_loud_when_chromium_missing(monkeypatch):
    """Missing Chromium → remediation line to stderr only, no stdout,
    precheck returns False."""
    monkeypatch.setattr(mcp_server, "_is_chromium_installed", lambda: False)
    stderr = io.StringIO()
    stdout = io.StringIO()
    monkeypatch.setattr(sys, "stderr", stderr)
    monkeypatch.setattr(sys, "stdout", stdout)
    assert mcp_server.precheck_browser() is False
    err = stderr.getvalue()
    assert "sift-agent setup" in err
    assert "chromium" in err.lower()
    # No stdout contamination under the precheck failure path.
    assert stdout.getvalue() == ""


def test_setup_invokes_crawl4ai_setup_when_available(monkeypatch):
    """When `crawl4ai-setup` is on PATH, the setup helper should prefer it
    over the playwright fallback."""
    calls: list[list[str]] = []

    def fake_call(cmd, *a, **kw):
        calls.append(cmd)
        return 0

    monkeypatch.setattr(mcp_server.shutil, "which", lambda x: "/usr/bin/crawl4ai-setup" if x == "crawl4ai-setup" else None)
    monkeypatch.setattr(mcp_server.subprocess, "call", fake_call)
    rc = mcp_server.setup_browser()
    assert rc == 0
    assert calls == [["crawl4ai-setup"]]


def test_setup_falls_back_to_playwright_when_no_crawl4ai_setup(monkeypatch):
    """When `crawl4ai-setup` is missing, fall back to
    `python -m playwright install chromium`."""
    calls: list[list[str]] = []

    def fake_call(cmd, *a, **kw):
        calls.append(cmd)
        return 0

    monkeypatch.setattr(mcp_server.shutil, "which", lambda x: None)
    monkeypatch.setattr(mcp_server.subprocess, "call", fake_call)
    rc = mcp_server.setup_browser()
    assert rc == 0
    assert len(calls) == 1
    cmd = calls[0]
    assert cmd[0] == sys.executable
    assert cmd[1:] == ["-m", "playwright", "install", "chromium"]


def test_setup_propagates_nonzero_exit(monkeypatch):
    """If the underlying install command returns non-zero, so do we."""
    monkeypatch.setattr(mcp_server.shutil, "which", lambda x: None)

    def fake_call(cmd, *a, **kw):
        return 7

    monkeypatch.setattr(mcp_server.subprocess, "call", fake_call)
    assert mcp_server.setup_browser() == 7


def test_setup_is_idempotent(monkeypatch):
    """Two consecutive setup runs both succeed (the install command itself
    is idempotent — re-running is a no-op)."""
    invocations: list[int] = [0]

    def fake_call(cmd, *a, **kw):
        invocations[0] += 1
        return 0

    monkeypatch.setattr(mcp_server.shutil, "which", lambda x: None)
    monkeypatch.setattr(mcp_server.subprocess, "call", fake_call)
    rc1 = mcp_server.setup_browser()
    rc2 = mcp_server.setup_browser()
    assert rc1 == 0
    assert rc2 == 0
    assert invocations[0] == 2
