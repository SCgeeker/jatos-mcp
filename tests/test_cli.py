"""jatos-cli: the same functions as the MCP tools, without any deploy command (tasks section 8)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from jatos_mcp import cli, server as srv

from _study_fixtures import STUDY_UUID, make_source

CLI = Path(cli.__file__)


def _commands():
    sub = next(a for a in cli.build_parser()._actions if a.dest == "command")
    return set(sub.choices)


def test_there_is_no_deploy_command():
    cmds = _commands()
    assert cli.DEPLOY_COMMANDS == ()
    assert not any(w in c for c in cmds for w in ("import", "deploy", "upload", "delete", "publish"))


def test_cli_code_never_references_the_import_function():
    import ast
    tree = ast.parse(CLI.read_text("utf-8"))
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert "import_jatos_study" not in names


def test_import_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["import", "x"])
    assert e.value.code == 2


def test_check_prints_json_and_exits_zero(tmp_path, capsys):
    src = make_source(tmp_path / "s")
    assert cli.main(["check", str(src)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["study"]["uuid"] == STUDY_UUID


def test_check_with_errors_exits_one(tmp_path, capsys):
    src = make_source(tmp_path / "s", data={"uuid": None})
    assert cli.main(["check", str(src)]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False


def test_build_matches_the_mcp_tool(tmp_path, capsys):
    src = make_source(tmp_path / "s")
    assert cli.main(["build", str(src), "--out", str(tmp_path / "a.jzip")]) == 0
    out = json.loads(capsys.readouterr().out)
    tool = srv.build_jatos_study(str(src), str(tmp_path / "b.jzip"))
    assert out["build_id"] == tool["build_id"] and out["sha256"] == tool["sha256"]


def test_server_commands_call_the_same_functions(monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(srv, "get_jatos_status", lambda url, token: seen.append((url, token)) or {"ok": True})
    monkeypatch.setattr(srv, "list_jatos_studies", lambda url, token: [{"id": 1, "uuid": "u", "title": "t"}])
    monkeypatch.setattr(srv, "export_jatos_result_files",
                        lambda url, token, study, out_dir, batch_id="", state="":
                        {"ok": True, "args": [study, out_dir, batch_id, state]})
    assert cli.main(["status", "--url", "http://h"]) == 0
    assert seen == [("http://h", "")]
    capsys.readouterr()
    assert cli.main(["studies", "--url", "http://h"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["uuid"] == "u"
    assert cli.main(["export-files", "--url", "http://h", "7", "out", "--state", "FINISHED"]) == 0
    assert json.loads(capsys.readouterr().out)["args"] == ["7", "out", "", "FINISHED"]


def test_error_result_exits_one(monkeypatch, capsys):
    monkeypatch.setattr(srv, "list_jatos_studies", lambda url, token: [{"error": "HTTP 401"}])
    assert cli.main(["studies", "--url", "http://h"]) == 1


def test_runs_as_a_script(tmp_path):
    """Started by file path, as the README shows: no parent package (BUG-019)."""
    src = make_source(tmp_path / "s")
    r = subprocess.run([sys.executable, str(CLI), "check", str(src)],
                       capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["ok"] is True


def test_results_commands_do_not_ask_for_a_run_url_by_default(monkeypatch):
    """Fetching a study code creates a study link on the server; reading results must not."""
    _cli = cli
    seen = {}
    monkeypatch.setattr(_cli._srv, "list_jatos_results",
                        lambda *a, **k: (seen.__setitem__("list", k), {"ok": True})[1])
    monkeypatch.setattr(_cli._srv, "export_jatos_results",
                        lambda *a, **k: (seen.__setitem__("export", k), {"ok": True})[1])
    _cli.main(["results", "--url", "http://x", "--token", "t", "7"])
    _cli.main(["export-results", "--url", "http://x", "--token", "t", "7", "out.csv"])
    assert seen["list"]["with_run_url"] is False and seen["export"]["with_run_url"] is False
    seen.clear()
    _cli.main(["results", "--url", "http://x", "--token", "t", "7", "--with-run-url"])
    assert seen["list"]["with_run_url"] is True
