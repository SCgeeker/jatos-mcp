"""The installed commands point at callables that exist (packaging, README "Install").

`pyproject.toml` declares `jatos-mcp` and `jatos-cli` as console scripts. An entry point that
names a missing function only fails when someone installs the package and runs the command,
so check every declared target here, under package import semantics, as an installed
command loads it.
"""
import importlib
import re
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


def _scripts() -> dict:
    # tomllib is 3.11+ and the floor is 3.10, so read the one table by hand.
    text = PYPROJECT.read_text(encoding="utf-8")
    block = re.search(r"^\[project\.scripts\]\n(.*?)(?=^\[)", text, re.S | re.M).group(1)
    return dict(re.findall(r'^([\w-]+)\s*=\s*"([^"]+)"', block, re.M))


def test_both_commands_are_declared():
    assert set(_scripts()) == {"jatos-mcp", "jatos-cli"}


def test_every_entry_point_resolves_to_a_callable():
    for name, target in _scripts().items():
        module_name, _, attr = target.partition(":")
        module = importlib.import_module(module_name)
        assert callable(getattr(module, attr, None)), f"{name} -> {target} is not callable"


def test_cli_entry_point_runs_help(capsys):
    cli = importlib.import_module("jatos_mcp.cli")
    try:
        cli.main(["--help"])
    except SystemExit as e:
        assert e.code == 0
    assert "jatos-cli" in capsys.readouterr().out
