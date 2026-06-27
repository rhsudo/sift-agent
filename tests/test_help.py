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
    assert "--summary" in out
    assert "--allow" in out
    assert "--block" in out
    assert "--cache-ttl" in out


def test_synthesize_help():
    code, out = _help(["synthesize", "--help"])
    assert code == 0
    assert "--llm-host" in out
    assert "--llm-model" in out


def test_describe_help():
    code, out = _help(["describe", "--help"])
    assert code == 0
    assert "--vlm" in out
    assert "--max-bytes" in out


def test_fetch_help():
    code, out = _help(["fetch", "--help"])
    assert code == 0
    assert "--prompt" in out


def test_cache_help():
    code, out = _help(["cache", "--help"])
    assert code == 0
    assert "stats" in out
    assert "clear" in out
