import re

from typer.testing import CliRunner

from sift.cli import app


_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _help(args):
    """Invoke the CLI and return (exit_code, ANSI-stripped stdout).

    Typer renders help via Rich, which styles option names so the leading
    dash is emitted as a separate ANSI span (e.g. ``--engines`` becomes
    ``\\x1b[1;36m-\\x1b[0m\\x1b[1;36m-engines\\x1b[0m``). Stripping the escape
    codes lets us assert on the plain option text.
    """
    r = CliRunner().invoke(app, args)
    return r.exit_code, _ANSI.sub("", r.stdout)


def test_root_help():
    code, out = _help(["--help"])
    assert code == 0
    assert "Usage:" in out
    assert "search" in out


def test_search_help():
    code, out = _help(["search", "--help"])
    assert code == 0
    assert "--engines" in out
    assert "--pretty" not in out
    assert "--allow" in out
    assert "--block" in out
    assert "--cache-ttl" in out
    # LLM-related flags must not appear in `search --help`.
    for bad in ("--summary", "--llm-host", "--llm-apikey", "--llm-model", "--vlm"):
        assert bad not in out, f"search help unexpectedly contains {bad}"


def test_fetch_help():
    code, out = _help(["fetch", "--help"])
    assert code == 0
    # LLM-related flags must not appear in `fetch --help`.
    for bad in ("--prompt", "--llm-host", "--llm-apikey", "--llm-model", "--vlm"):
        assert bad not in out, f"fetch help unexpectedly contains {bad}"


def test_cache_help():
    code, out = _help(["cache", "--help"])
    assert code == 0
    assert "stats" in out
    assert "clear" in out


def test_synthesize_command_unknown():
    """`synthesize` is no longer a top-level command."""
    r = CliRunner().invoke(app, ["synthesize", "--help"])
    assert r.exit_code != 0
    assert "No such command" in (r.output + (r.stderr or ""))


def test_describe_command_unknown():
    """`describe` is no longer a top-level command."""
    r = CliRunner().invoke(app, ["describe", "--help"])
    assert r.exit_code != 0
    assert "No such command" in (r.output + (r.stderr or ""))


def test_llm_flags_rejected_by_search():
    """LLM flags on `search` should be rejected as unknown options."""
    for flag in ("--llm-host", "--llm-apikey", "--llm-model", "--vlm", "--summary"):
        r = CliRunner().invoke(app, ["search", "q", flag])
        assert r.exit_code != 0, f"{flag} unexpectedly accepted by search"


def test_llm_flags_rejected_by_fetch():
    """LLM flags on `fetch` should be rejected as unknown options."""
    for flag in ("--llm-host", "--llm-apikey", "--llm-model", "--vlm", "--prompt"):
        r = CliRunner().invoke(app, ["fetch", "https://x.example", flag])
        assert r.exit_code != 0, f"{flag} unexpectedly accepted by fetch"
