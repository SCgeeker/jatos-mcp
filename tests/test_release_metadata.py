"""Release metadata agrees with itself (release workflow, MCP Registry ownership check).

The MCP Registry accepts a PyPI package only if the package description (README.md, which
pyproject.toml names as the readme) contains `mcp-name: <the name in server.json>`, and the
name is compared case-sensitively against `io.github.<GitHub login>/...`. A mismatch is found
only after the package is on PyPI, where that version can never be uploaded again.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _pyproject() -> str:
    return (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def _server_json() -> dict:
    return json.loads((ROOT / "server.json").read_text(encoding="utf-8"))


def test_readme_carries_the_registry_name():
    readme = re.search(r'^readme\s*=\s*"([^"]+)"', _pyproject(), re.M).group(1)
    text = (ROOT / readme).read_text(encoding="utf-8")
    names = re.findall(r"mcp-name:\s*(\S+?)(?:\s|-->|$)", text)
    assert names == [_server_json()["name"]], names


def test_registry_name_uses_the_github_login_as_written():
    assert _server_json()["name"] == "io.github.SCgeeker/jatos-mcp"


def test_versions_agree():
    version = re.search(r'^version\s*=\s*"([^"]+)"', _pyproject(), re.M).group(1)
    sj = _server_json()
    assert sj["version"] == version
    assert [(p["registryType"], p["identifier"], p["version"]) for p in sj["packages"]] == [
        ("pypi", "jatos-mcp", version)]
