"""check_jatos_study: errors vs warnings (openspec: add-jatos-study-toolset, design D3, tasks 5.1/5.2).

Each error and warning has a minimal broken source built in tmp_path.  The rules mirror the
JATOS 3.11.3 importer, tag v3.11.3 of JATOS/JATOS (see study_source.py for file references).
"""
import json
import os

import pytest

from jatos_mcp.check import check_jatos_study

from _study_fixtures import COMP_UUID_A, COMP_UUID_B, WIRED_HTML, make_source


def codes(items):
    return [i["code"] for i in items]


def test_minimal_source_is_clean(tmp_path):
    r = check_jatos_study(str(make_source(tmp_path / "s")))
    assert r["ok"] is True
    assert r["errors"] == [] and r["warnings"] == []
    assert r["components"][0]["loads_jatos_js"] == "script_tag"
    assert r["wiring"]["submit_calls"] == ["endStudy", "submitResultData"]
    assert r["wiring"]["build_id_read"] is True


# ── errors ────────────────────────────────────────────────────────────────────

def test_no_jas(tmp_path):
    (tmp_path / "s" / "minimal").mkdir(parents=True)
    r = check_jatos_study(str(tmp_path / "s"))
    assert r["ok"] is False and codes(r["errors"]) == ["JAS_MISSING"]


def test_two_jas_files_are_named(tmp_path):
    src = make_source(tmp_path / "s")
    (src / "other.jas").write_text("{}", "utf-8")
    r = check_jatos_study(str(src))
    assert codes(r["errors"]) == ["JAS_MULTIPLE"]
    assert r["errors"][0]["files"] == ["other.jas", "study.jas"]


def test_unparseable_jas(tmp_path):
    src = make_source(tmp_path / "s")
    (src / "study.jas").write_text("{not json", "utf-8")
    assert codes(check_jatos_study(str(src))["errors"]) == ["JAS_UNPARSEABLE"]


def test_unsupported_version_is_error_legacy_is_warning(tmp_path):
    src = make_source(tmp_path / "s")
    jas = json.loads((src / "study.jas").read_text())
    jas["version"] = "4"
    (src / "study.jas").write_text(json.dumps(jas))
    assert "JAS_VERSION" in codes(check_jatos_study(str(src))["errors"])
    jas["version"] = "2"
    (src / "study.jas").write_text(json.dumps(jas))
    r = check_jatos_study(str(src))
    assert r["ok"] and "JAS_VERSION_OLD" in codes(r["warnings"])


def test_dirname_mismatch_states_both_names(tmp_path):
    src = make_source(tmp_path / "s", data={"dirName": "abc"}, dir_name="xyz")
    r = check_jatos_study(str(src))
    # JATOS renames the only directory to dirName on import (ImportExportService.moveStudyAssetsDir):
    # a warning, not an error (jsPsych Builder 4.4.0 exports look like this)
    assert r["ok"] is True
    w = next(w for w in r["warnings"] if w["code"] == "DIRNAME_MISMATCH")
    assert w["dir_name"] == "abc" and w["found"] == "xyz"


def test_dirname_mismatch_with_two_dirs_is_error(tmp_path):
    src = make_source(tmp_path / "s", data={"dirName": "abc"}, dir_name="xyz")
    (src / "other").mkdir()
    r = check_jatos_study(str(src))
    assert {"ASSETS_DIR_MISSING", "DIRS_MULTIPLE"} <= set(codes(r["errors"]))


@pytest.mark.parametrize("name", ["study_assets", "bad name", "a:b"])
def test_dirname_rejected_by_jatos(tmp_path, name):
    # The folder gets a portable name: Windows cannot create "a:b" (the one failure on csc's
    # machine). The single folder is read as the assets directory under dirName either way.
    src = make_source(tmp_path / "s", data={"dirName": name}, dir_name="assets_folder")
    assert "DIRNAME_INVALID" in codes(check_jatos_study(str(src))["errors"])


def test_second_top_level_directory(tmp_path):
    src = make_source(tmp_path / "s")
    (src / "__MACOSX").mkdir()
    assert "DIRS_MULTIPLE" in codes(check_jatos_study(str(src))["errors"])


def test_missing_study_uuid_names_field_and_file(tmp_path):
    src = make_source(tmp_path / "s", data={"uuid": None})
    r = check_jatos_study(str(src))
    e = next(e for e in r["errors"] if e["code"] == "STUDY_UUID_MISSING")
    assert e["field"] == "data.uuid" and e["file"] == "study.jas"


def test_component_without_uuid_names_its_title(tmp_path):
    comp = {"title": "Questionnaire", "htmlFilePath": "index.html"}
    r = check_jatos_study(str(make_source(tmp_path / "s", data={"componentList": [comp]})))
    e = next(e for e in r["errors"] if e["code"] == "COMPONENT_UUID_MISSING")
    assert e["component"] == "Questionnaire"


def test_duplicate_component_uuid_names_both(tmp_path):
    comps = [{"uuid": COMP_UUID_A, "title": "One", "htmlFilePath": "index.html"},
             {"uuid": COMP_UUID_A, "title": "Two", "htmlFilePath": "index.html"}]
    r = check_jatos_study(str(make_source(tmp_path / "s", data={"componentList": comps})))
    e = next(e for e in r["errors"] if e["code"] == "COMPONENT_UUID_DUPLICATE")
    assert e["components"] == ["One", "Two"]


def test_missing_component_file_names_component_and_path(tmp_path):
    comps = [{"uuid": COMP_UUID_A, "title": "Task", "htmlFilePath": "index.html"},
             {"uuid": COMP_UUID_B, "title": "Debrief", "htmlFilePath": "debrief.html"}]
    r = check_jatos_study(str(make_source(tmp_path / "s", data={"componentList": comps})))
    assert r["ok"] is False
    e = next(e for e in r["errors"] if e["code"] == "HTML_FILE_MISSING")
    assert e["component"] == "Debrief" and e["path"] == "debrief.html"


@pytest.mark.parametrize("path", ["../other/index.html", "/etc/passwd.html", "sub/../../x.html"])
def test_path_escaping_assets_is_error(tmp_path, path):
    comps = [{"uuid": COMP_UUID_A, "title": "Task", "htmlFilePath": path}]
    r = check_jatos_study(str(make_source(tmp_path / "s", data={"componentList": comps})))
    assert r["ok"] is False and "HTML_PATH_ESCAPES" in codes(r["errors"])


def test_path_jatos_would_refuse(tmp_path):
    comps = [{"uuid": COMP_UUID_A, "title": "Task", "htmlFilePath": "my page.html"}]
    files = {"my page.html": WIRED_HTML}
    r = check_jatos_study(str(make_source(tmp_path / "s", data={"componentList": comps}, files=files)))
    assert "HTML_PATH_INVALID" in codes(r["errors"])


def test_missing_title(tmp_path):
    r = check_jatos_study(str(make_source(tmp_path / "s", data={"title": " "})))
    assert "TITLE_MISSING" in codes(r["errors"])


def test_html_in_title(tmp_path):
    r = check_jatos_study(str(make_source(tmp_path / "s", data={"title": "<b>Study</b>"})))
    assert "HTML_NOT_ALLOWED" in codes(r["errors"])


def test_input_must_be_json_text(tmp_path):
    r = check_jatos_study(str(make_source(tmp_path / "s", data={"studyInput": {"a": 1}})))
    assert "INPUT_NOT_TEXT" in codes(r["errors"])
    r = check_jatos_study(str(make_source(tmp_path / "t", data={"studyInput": "{a:1}"})))
    assert "INPUT_INVALID_JSON" in codes(r["errors"])


def test_both_input_aliases_with_values_are_ambiguous(tmp_path):
    r = check_jatos_study(str(make_source(tmp_path / "s",
                                          data={"studyInput": '{"a":1}', "jsonData": '{"b":2}'})))
    assert "INPUT_AMBIGUOUS" in codes(r["errors"])


def test_unknown_worker_type(tmp_path):
    batches = [{"title": "Default", "allowedWorkerTypes": ["GeneralMultiple", "Everyone"]}]
    r = check_jatos_study(str(make_source(tmp_path / "s", data={"batchList": batches})))
    assert "WORKER_TYPE_UNKNOWN" in codes(r["errors"])


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="no symlinks")
def test_symlink_in_assets_is_error(tmp_path):
    outside = tmp_path / "secret.txt"
    outside.write_text("x")
    src = make_source(tmp_path / "s")
    try:
        os.symlink(outside, src / "minimal" / "link.txt")
    except OSError:
        pytest.skip("cannot create symlinks here")
    assert "SYMLINK" in codes(check_jatos_study(str(src))["errors"])


def test_missing_source_dir_does_not_raise(tmp_path):
    r = check_jatos_study(str(tmp_path / "nope"))
    assert r["ok"] is False and codes(r["errors"]) == ["SOURCE_NOT_DIR"]


# ── warnings: never errors ────────────────────────────────────────────────────

def test_missing_jatos_js_is_warning_naming_component(tmp_path):
    html = WIRED_HTML.replace('<script src="jatos.js"></script>', "")
    r = check_jatos_study(str(make_source(tmp_path / "s", files={"index.html": html})))
    assert r["ok"] is True
    w = next(w for w in r["warnings"] if w["code"] == "NO_JATOS_JS")
    assert w["component"] == "Task"
    assert r["components"][0]["loads_jatos_js"] is False


# D3 follow-up (evaluation of 2026-12-14): known false positives on official examples

def test_runtime_loaded_jatos_js_is_not_warned(tmp_path):
    """PsychoJS example: index.html has no jatos.js tag; stroop.js does jQuery.getScript("jatos.js")."""
    html = '<html><head><script src="./stroop.js" type="module"></script></head></html>'
    js = ('jQuery.getScript("jatos.js"); var b = jatos.studyInput.jatos_mcp_build_id;'
          ' jatos.submitResultData({}); jatos.endStudy();')
    r = check_jatos_study(str(make_source(tmp_path / "s", files={"index.html": html, "stroop.js": js})))
    assert r["warnings"] == []
    assert r["components"][0]["loads_jatos_js"] == "runtime"
    assert r["wiring"]["jatos_js_runtime_load"] is True


def test_script_tag_alone_is_not_a_runtime_load(tmp_path):
    html = WIRED_HTML.replace('<script src="jatos.js"></script>', "") + '<p>see "jatos.js" docs</p>'
    r = check_jatos_study(str(make_source(tmp_path / "s", files={"index.html": html})))
    # a quoted literal anywhere counts as a run-time load: deliberately lenient (warning-level rule)
    assert r["components"][0]["loads_jatos_js"] == "runtime"
    r2 = check_jatos_study(str(make_source(tmp_path / "t")))
    assert r2["wiring"]["jatos_js_runtime_load"] is False


def test_alias_calls_count(tmp_path):
    """Ouvrai example: jatosApi = window.jatos; jatosApi.submitResultData(...); jatosApi.endStudy()."""
    html = '<html><head><script src="jatos.js"></script><script src="demo.js"></script></head></html>'
    js = ("let jatosApi;\njatosApi = window.jatos;\nvar b = jatosApi.studyInput.jatos_mcp_build_id;\n"
          "jatosApi.submitResultData({a: 1}).then(() => jatosApi.endStudy());")
    r = check_jatos_study(str(make_source(tmp_path / "s", files={"index.html": html, "demo.js": js})))
    assert r["warnings"] == []
    assert r["wiring"]["jatos_aliases"] == ["jatosApi"]
    assert r["wiring"]["submit_calls"] == ["endStudy", "submitResultData"]


def test_comparisons_are_not_aliases(tmp_path):
    js = "if (x == jatos) {}; if (typeof jatos === 'undefined') {}; var y = jatos.studyInput;"
    html = WIRED_HTML.replace("</head>", '<script src="a.js"></script></head>')
    r = check_jatos_study(str(make_source(tmp_path / "s", files={"index.html": html, "a.js": js})))
    assert r["wiring"]["jatos_aliases"] == []


def test_window_jatos_calls_count(tmp_path):
    html = ('<html><head><script src="jatos.js"></script></head><body><script>'
            'window.jatos.studyInput.jatos_mcp_build_id; window.jatos.appendResultData("x");'
            ' window.jatos.endStudyAndRedirect("https://example.org");</script></body></html>')
    r = check_jatos_study(str(make_source(tmp_path / "s", files={"index.html": html})))
    assert r["warnings"] == []


def test_jatos_own_absolute_jatos_js_path_is_fine(tmp_path):
    """OSWeb exports load JATOS's /assets/javascripts/jatos.js: wired, and not an ABSOLUTE_PATH."""
    html = WIRED_HTML.replace('src="jatos.js"', 'src="/assets/javascripts/jatos.js"')
    r = check_jatos_study(str(make_source(tmp_path / "s", files={"index.html": html})))
    assert r["warnings"] == []
    assert r["components"][0]["loads_jatos_js"] == "script_tag"


def test_no_submit_and_no_end_are_warnings(tmp_path):
    html = '<html><head><script src="jatos.js"></script></head><body>' \
           "<script>var x = jatos.studyInput.jatos_mcp_build_id;</script></body></html>"
    r = check_jatos_study(str(make_source(tmp_path / "s", files={"index.html": html})))
    assert r["ok"] is True
    assert {"NO_SUBMIT_CALL", "NO_END_CALL"} <= set(codes(r["warnings"]))


def test_calls_found_in_separate_js_file(tmp_path):
    html = '<html><head><script src="jatos.js"></script><script src="js/task.js"></script></head></html>'
    js = "jatos.studyInput.jatos_mcp_build_id; jatos.appendResultData({a:1}); jatos.startNextComponent();"
    r = check_jatos_study(str(make_source(tmp_path / "s", files={"index.html": html, "js/task.js": js})))
    assert r["warnings"] == []
    assert "appendResultData" in r["wiring"]["submit_calls"]


def test_absolute_and_plain_http_resources_are_warnings(tmp_path):
    html = WIRED_HTML.replace(
        "</head>", '<script src="/study_assets/minimal/lib.js"></script>'
                   '<img src="http://example.org/a.png"><a href="http://example.org/">link</a>'
                   '<script src="/assets/javascripts/jatos.js"></script></head>')
    r = check_jatos_study(str(make_source(tmp_path / "s", files={"index.html": html})))
    assert r["ok"] is True
    ws = {w["code"]: w for w in r["warnings"]}
    assert ws["ABSOLUTE_PATH"]["url"] == "/study_assets/minimal/lib.js"
    assert ws["PLAIN_HTTP"]["url"] == "http://example.org/a.png"
    # navigation links and JATOS's own jatos.js are not resources to warn about
    assert len([w for w in r["warnings"] if w["code"] in ("ABSOLUTE_PATH", "PLAIN_HTTP")]) == 2


def test_build_id_not_read_is_warning(tmp_path):
    html = WIRED_HTML.replace("build: jatos.studyInput.jatos_mcp_build_id", "x: 1")
    r = check_jatos_study(str(make_source(tmp_path / "s", files={"index.html": html})))
    assert r["ok"] is True and codes(r["warnings"]) == ["BUILD_ID_NOT_READ"]


def test_top_level_extra_file_is_warning(tmp_path):
    src = make_source(tmp_path / "s")
    (src / "notes.txt").write_text("x")
    r = check_jatos_study(str(src))
    assert r["ok"] is True and "TOP_LEVEL_FILE_IGNORED" in codes(r["warnings"])


def test_ok_iff_no_errors(tmp_path):
    for r in (check_jatos_study(str(make_source(tmp_path / "a"))),
              check_jatos_study(str(make_source(tmp_path / "b", data={"uuid": ""})))):
        assert r["ok"] is (not r["errors"])


def test_parent_path_to_jatos_js_is_warned(tmp_path):
    """A page in an assets subfolder must still load "jatos.js": JATOS serves every component at
    /publix/<study result>/<component uuid>/start, so "../jatos.js" is a 404 (JATOS 3.11.3, task 8b.11)."""
    html = WIRED_HTML.replace('src="jatos.js"', 'src="../jatos.js"')
    r = check_jatos_study(str(make_source(tmp_path / "s", files={"index.html": html})))
    ws = [w for w in r["warnings"] if w["code"] == "JATOS_JS_PARENT_PATH"]
    assert r["ok"] and len(ws) == 1 and ws[0]["url"] == "../jatos.js" and ws[0]["path"].endswith("index.html")


def test_a_study_file_named_jatos_js_in_a_parent_folder_is_not_warned(tmp_path):
    """Only the bare library name is meant: OSWeb ships its own js/jatos.js."""
    html = WIRED_HTML.replace("</head>", '<script src="../js/jatos.js"></script></head>')
    r = check_jatos_study(str(make_source(tmp_path / "s", files={"index.html": html})))
    assert "JATOS_JS_PARENT_PATH" not in [w["code"] for w in r["warnings"]]
