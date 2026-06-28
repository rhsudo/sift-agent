"""On a search, stdout must be pure JSON; nothing else may leak."""
from __future__ import annotations

import json


def test_stdout_is_clean_json(tmp_path, bundled_settings):
    log = tmp_path / "out.log"
    # Patch processors so we don't hit the network.
    import sift.bootstrap as bs
    bs.bootstrap(log_file=log)
    import sift.runner as runner
    runner._initialize_once()
    import searx.search as ss

    class StubProcessor:
        class engine:
            timeout = 1.0
        def get_params(self, sq, category): return {}
        def extend_container_if_suspended(self, c): return False
        def search(self, q, p, c, st, t):
            c.extend("wikipedia", [{"url": "https://example.org/u", "title": "t", "content": "", "engine": "wikipedia"}])

    ss.PROCESSORS["wikipedia"] = StubProcessor()
    from searx.search.models import EngineRef
    import sift.engines as eng
    orig = eng.resolve_engines
    eng.resolve_engines = lambda names, category: [EngineRef("wikipedia", "general")]
    try:
        from typer.testing import CliRunner
        from sift.cli import app
        r = CliRunner().invoke(app, [
            "search", "hello", "--engines", "wikipedia",
            "--log-file", str(log),
        ])
    finally:
        eng.resolve_engines = orig

    assert r.exit_code == 0, r.stdout
    # Every non-empty stdout line should be part of one JSON document.
    data = json.loads(r.stdout)
    assert data["results"][0]["url"] == "https://example.org/u"
    # No log markers leaked.
    for line in r.stdout.splitlines():
        assert " WARNING " not in line
        assert " ERROR " not in line
    # No LLM fields should appear in search output.
    assert "summary" not in data
    assert "llm_error" not in data
    assert "processed_markdown" not in data
