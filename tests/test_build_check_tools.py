"""build_jatos_study / check_jatos_study are MCP tools and work when the server is launched
as a script (BUG-019: relative imports fail there, so the tools must fall back)."""
import importlib.util
import json
import sys
import zipfile
from pathlib import Path

import pytest

from jatos_mcp import server as srv

from _study_fixtures import make_source

SERVER_PY = Path(__file__).resolve().parents[1] / "src" / "jatos_mcp" / "server.py"


@pytest.fixture(scope="module")
def script_mode_server():
    spec = importlib.util.spec_from_file_location("server_script_mode_build", SERVER_PY)
    mod = importlib.util.module_from_spec(spec)
    pkg_dir = str(SERVER_PY.parent)
    added = pkg_dir not in sys.path
    if added:
        sys.path.insert(0, pkg_dir)
    sys.modules["server_script_mode_build"] = mod
    try:
        spec.loader.exec_module(mod)
        assert not mod.__package__
        yield mod
    finally:
        sys.modules.pop("server_script_mode_build", None)
        for name in ("adopt", "build", "check", "study_source", "study_input"):
            sys.modules.pop(name, None)
        if added:
            sys.path.remove(pkg_dir)


def test_tools_are_registered():
    names = {t.name for t in srv.mcp._tool_manager.list_tools()}
    assert {"build_jatos_study", "check_jatos_study", "export_jatos_study",
            "check_jatos_study_input"} <= names


def test_package_mode_calls(tmp_path):
    src = make_source(tmp_path / "s")
    assert srv.check_jatos_study(str(src))["ok"] is True
    r = srv.build_jatos_study(str(src), str(tmp_path / "a.jzip"))
    assert r["ok"] is True and zipfile.is_zipfile(r["jzip_path"])


def test_script_mode_calls(script_mode_server, tmp_path):
    src = make_source(tmp_path / "s")
    assert script_mode_server.check_jatos_study(str(src))["ok"] is True
    r = script_mode_server.build_jatos_study(str(src), str(tmp_path / "a.jzip"))
    assert r["ok"] is True, r
    json.dumps(r)  # tool results must be JSON-serialisable


def test_script_mode_adopt(script_mode_server, tmp_path):
    folder = tmp_path / "exp"
    folder.mkdir()
    (folder / "index.html").write_text("<script src='jatos.js'></script>")
    r = script_mode_server.build_jatos_study(str(tmp_path / "src"), str(tmp_path / "a.jzip"),
                                             adopt_from=str(folder), study_title="T")
    assert r["ok"] is True, r
    assert r["adopt"]["first_time"] is True


def test_script_mode_study_input_import(script_mode_server, tmp_path):
    # no server needed: an unreadable source is answered before any request
    r = script_mode_server.check_jatos_study_input("http://127.0.0.1:1", "t", str(tmp_path / "none"))
    assert r["ok"] is False and "cannot read" in r["error"]
