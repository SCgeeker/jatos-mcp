"""build_jatos_study(adopt_from=...): merge a native export into a persistent study source
(openspec: add-jatos-study-toolset, design D1 "adopt"; evaluation of 2026-12-14).

Native exporters do not keep identity: lab.js and jsPsych Builder write new uuids on every
export, OSWeb writes no component uuid, PsychoPy/SurveyJS have no .jas, and all write a null
studyInput.  The source directory owns identity and study input; the export brings content.
"""
import json
import uuid
import zipfile
from pathlib import Path

import pytest

from jatos_mcp.build import build_jatos_study
from jatos_mcp.study_source import BUILD_ID_KEY

from _study_fixtures import COMP_UUID_A, COMP_UUID_B, STUDY_UUID, WIRED_HTML, make_source

EXAMPLES = Path(__file__).parent / "fixtures" / "examples"


def _jas(src: Path) -> dict:
    return json.loads(next(src.glob("*.jas")).read_text("utf-8"))


def native_export(root: Path, *, title="Task v2", dir_name="task_v2", comps=None, files=None,
                  study_uuid=None, with_component_uuid=True, as_zip=True):
    """A lab.js / jsPsych Builder style export: fresh uuids, null studyInput."""
    comps = comps or [{"title": "Main", "htmlFilePath": "index.html"}]
    for c in comps:
        if with_component_uuid:
            c.setdefault("uuid", str(uuid.uuid4()))
        c.setdefault("jsonData", None)
    jas = {"version": "3", "data": {
        "uuid": study_uuid or str(uuid.uuid4()), "title": title, "description": "", "groupStudy": False,
        "dirName": dir_name, "comments": None, "jsonData": None, "componentList": comps,
        "batchList": [{"title": "Default", "allowedWorkerTypes": ["GeneralSingle"]}]}}
    files = files or {"index.html": WIRED_HTML.replace("412", "999")}
    if not as_zip:
        d = root
        d.mkdir(parents=True)
        (d / "info.jas").write_text(json.dumps(jas))
        for rel, text in files.items():
            p = d / dir_name / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        return d
    root.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(root, "w") as zf:
        zf.writestr("info.jas", json.dumps(jas))
        for rel, text in files.items():
            zf.writestr(f"{dir_name}/{rel}", text)
    return root


# ── existing source: identity and study input are kept ───────────────────────

def test_reexport_keeps_identity_studyinput_and_batches(tmp_path):
    src = make_source(tmp_path / "src", data={
        "studyInput": '{"conditions":["a","b"]}', "endRedirectUrl": "https://example.org/done",
        "batchList": [{"title": "Lab", "allowedWorkerTypes": ["PersonalSingle"]}]})
    exp = native_export(tmp_path / "exports" / "v2.jzip")
    r = build_jatos_study(str(src), str(tmp_path / "out.jzip"), adopt_from=str(exp))
    assert r["ok"] is True, r
    data = _jas(src)["data"]
    assert data["uuid"] == STUDY_UUID                      # not the export's fresh uuid
    assert data["title"] == "Minimal study"                # not "Task v2"
    assert data["dirName"] == "minimal"                    # not "task_v2"
    assert data["componentList"][0]["uuid"] == COMP_UUID_A
    assert json.loads(data["studyInput"]) == {"conditions": ["a", "b"]}  # source copy has no build id
    assert data["endRedirectUrl"] == "https://example.org/done"
    assert data["batchList"] == [{"title": "Lab", "allowedWorkerTypes": ["PersonalSingle"]}]
    assert "999" in (src / "minimal" / "index.html").read_text()   # content from the export
    packed = json.loads(zipfile.ZipFile(r["jzip_path"]).read("study.jas"))["data"]
    assert json.loads(packed["studyInput"]) == {"conditions": ["a", "b"], BUILD_ID_KEY: r["build_id"]}
    assert r["adopt"]["first_time"] is False and r["adopt"]["dropped_source_components"] == []


def test_export_assets_replace_source_assets_and_backup_is_kept(tmp_path):
    src = make_source(tmp_path / "src", files={"index.html": WIRED_HTML, "old.js": "// gone"})
    exp = native_export(tmp_path / "v2.jzip", files={"index.html": WIRED_HTML, "new.js": "// new"})
    r = build_jatos_study(str(src), str(tmp_path / "out.jzip"), adopt_from=str(exp))
    assert r["ok"], r
    assert not (src / "minimal" / "old.js").exists() and (src / "minimal" / "new.js").exists()
    backup = Path(r["adopt"]["backup_dir"])
    assert (backup / "minimal" / "old.js").exists() and (backup / "study.jas").exists()


def test_component_content_comes_from_export_settings_from_source(tmp_path):
    src = make_source(tmp_path / "src", data={"componentList": [
        {"uuid": COMP_UUID_A, "title": "Old", "htmlFilePath": "index.html", "reloadable": True,
         "active": True, "comments": "set in JATOS", "componentInput": '{"old": 1}'}]})
    exp = native_export(tmp_path / "v2.jzip", comps=[
        {"title": "New", "htmlFilePath": "abc123.html", "reloadable": False, "jsonData": '{"subject": "0,1"}'}],
        files={"abc123.html": WIRED_HTML})
    r = build_jatos_study(str(src), str(tmp_path / "out.jzip"), adopt_from=str(exp))
    assert r["ok"], r
    c = _jas(src)["data"]["componentList"][0]
    assert (c["uuid"], c["reloadable"], c["comments"]) == (COMP_UUID_A, True, "set in JATOS")
    assert (c["title"], c["htmlFilePath"], c["jsonData"]) == ("New", "abc123.html", '{"subject": "0,1"}')
    assert "componentInput" not in c


def test_component_count_mismatch_refused_without_map(tmp_path):
    src = make_source(tmp_path / "src")
    exp = native_export(tmp_path / "v2.jzip", comps=[
        {"title": "Intro", "htmlFilePath": "index.html"}, {"title": "Task", "htmlFilePath": "index.html"}])
    before = (src / "study.jas").read_text()
    r = build_jatos_study(str(src), str(tmp_path / "out.jzip"), adopt_from=str(exp))
    assert r["ok"] is False and "component_map" in r["error"]
    assert (src / "study.jas").read_text() == before
    assert not (tmp_path / "out.jzip").exists()


def test_component_map_keeps_and_adds(tmp_path):
    src = make_source(tmp_path / "src")
    exp = native_export(tmp_path / "v2.jzip", comps=[
        {"title": "Intro", "htmlFilePath": "index.html"}, {"title": "Task", "htmlFilePath": "index.html"}])
    r = build_jatos_study(str(src), str(tmp_path / "out.jzip"), adopt_from=str(exp),
                          component_map=[None, 0])
    assert r["ok"], r
    comps = _jas(src)["data"]["componentList"]
    assert comps[1]["uuid"] == COMP_UUID_A
    assert comps[0]["uuid"] not in (COMP_UUID_A, None)
    assert [p["new"] for p in r["adopt"]["pairing"]] == [True, False]
    # the new uuid is now in the source: adopting the same export again keeps it
    first_new = comps[0]["uuid"]
    r2 = build_jatos_study(str(src), str(tmp_path / "out2.jzip"), adopt_from=str(exp))
    assert r2["ok"], r2
    assert [c["uuid"] for c in _jas(src)["data"]["componentList"]] == [first_new, COMP_UUID_A]


def test_dropped_component_is_reported(tmp_path):
    src = make_source(tmp_path / "src", data={"componentList": [
        {"uuid": COMP_UUID_A, "title": "Keep", "htmlFilePath": "index.html"},
        {"uuid": COMP_UUID_B, "title": "Drop", "htmlFilePath": "index.html"}]})
    exp = native_export(tmp_path / "v2.jzip")
    r = build_jatos_study(str(src), str(tmp_path / "out.jzip"), adopt_from=str(exp), component_map=[0])
    assert r["ok"], r
    assert r["adopt"]["dropped_source_components"] == ["Drop"]


@pytest.mark.parametrize("bad", [[0, 0], [5], ["x"]])
def test_invalid_component_map_refused(tmp_path, bad):
    src = make_source(tmp_path / "src")
    comps = [{"title": f"C{i}", "htmlFilePath": "index.html"} for i in range(len(bad))]
    exp = native_export(tmp_path / "v2.jzip", comps=comps)
    r = build_jatos_study(str(src), str(tmp_path / "out.jzip"), adopt_from=str(exp), component_map=bad)
    assert r["ok"] is False


def test_broken_export_leaves_source_untouched(tmp_path):
    src = make_source(tmp_path / "src")
    exp = native_export(tmp_path / "v2.jzip", comps=[{"title": "Main", "htmlFilePath": "missing.html"}])
    before = (src / "study.jas").read_text()
    r = build_jatos_study(str(src), str(tmp_path / "out.jzip"), adopt_from=str(exp))
    assert r["ok"] is False and "left unchanged" in r["error"]
    assert (src / "study.jas").read_text() == before
    assert (src / "minimal" / "index.html").read_text() == WIRED_HTML


def test_export_folder_works_like_archive(tmp_path):
    src = make_source(tmp_path / "src")
    exp = native_export(tmp_path / "v2", as_zip=False)
    r = build_jatos_study(str(src), str(tmp_path / "out.jzip"), adopt_from=str(exp))
    assert r["ok"], r


def test_zip_slip_export_refused(tmp_path):
    bad = tmp_path / "evil.jzip"
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("info.jas", "{}")
        zf.writestr("../escape.txt", "x")
    r = build_jatos_study(str(tmp_path / "src"), str(tmp_path / "o.jzip"), adopt_from=str(bad))
    assert r["ok"] is False and "outside" in r["error"]
    assert not (tmp_path / "escape.txt").exists()


# ── first adoption creates the source once ───────────────────────────────────

def test_first_adoption_of_osweb_export_fills_component_uuid_once(tmp_path):
    """OSWeb keeps the study uuid but writes no component uuid and a new htmlFilePath each time."""
    study_uuid = str(uuid.uuid4())
    v1 = native_export(tmp_path / "v1.jzip", dir_name=study_uuid, study_uuid=study_uuid,
                       with_component_uuid=False, comps=[{"title": "OSWeb experiment", "htmlFilePath": "h1.html"}],
                       files={"h1.html": WIRED_HTML})
    src = tmp_path / "src"
    r = build_jatos_study(str(src), str(tmp_path / "o1.jzip"), adopt_from=str(v1))
    assert r["ok"], r
    assert r["adopt"]["first_time"] is True
    assert r["adopt"]["identity_created"] == ["component uuid of 'OSWeb experiment'"]
    comp_uuid = _jas(src)["data"]["componentList"][0]["uuid"]

    v2 = native_export(tmp_path / "v2.jzip", dir_name=study_uuid, study_uuid=study_uuid,
                       with_component_uuid=False, comps=[{"title": "OSWeb experiment", "htmlFilePath": "h2.html"}],
                       files={"h2.html": WIRED_HTML})
    r2 = build_jatos_study(str(src), str(tmp_path / "o2.jzip"), adopt_from=str(v2))
    assert r2["ok"], r2
    c = _jas(src)["data"]["componentList"][0]
    assert c["uuid"] == comp_uuid and c["htmlFilePath"] == "h2.html"
    assert r2["adopt"]["identity_created"] == []


def test_first_adoption_keeps_export_identity_then_fixes_it(tmp_path):
    """lab.js-style: the first export's uuids become the study's; later exports cannot change them."""
    v1 = native_export(tmp_path / "v1.jzip")
    v1_uuid = json.loads(zipfile.ZipFile(v1).read("info.jas"))["data"]["uuid"]
    src = tmp_path / "src"
    assert build_jatos_study(str(src), str(tmp_path / "o1.jzip"), adopt_from=str(v1))["ok"]
    v2 = native_export(tmp_path / "v2.jzip", title="Task v3", dir_name="task_v3")
    assert build_jatos_study(str(src), str(tmp_path / "o2.jzip"), adopt_from=str(v2))["ok"]
    data = _jas(src)["data"]
    assert data["uuid"] == v1_uuid and data["dirName"] == "task_v2" and data["title"] == "Task v2"


def test_first_adoption_of_assets_only_export(tmp_path):
    """PsychoPy / SurveyJS / hand-written: no .jas, one HTML file."""
    folder = tmp_path / "stroop"
    folder.mkdir()
    (folder / "index.html").write_text(WIRED_HTML)
    (folder / "stroop.js").write_text("// task")
    src = tmp_path / "src"
    r = build_jatos_study(str(src), str(tmp_path / "o.jzip"), adopt_from=str(folder), study_title="Stroop")
    assert r["ok"], r
    data = _jas(src)["data"]
    assert data["title"] == "Stroop" and data["dirName"] == "stroop"
    assert data["componentList"][0]["htmlFilePath"] == "index.html"
    assert set(r["adopt"]["identity_created"]) == {"study uuid", "component uuid of 'index'"}
    assert (src / "stroop" / "stroop.js").exists()


def test_assets_only_export_with_several_pages_needs_components(tmp_path):
    folder = tmp_path / "survey"
    folder.mkdir()
    for name in ("consent.html", "survey.html"):
        (folder / name).write_text(WIRED_HTML)
    r = build_jatos_study(str(tmp_path / "src"), str(tmp_path / "o.jzip"), adopt_from=str(folder))
    assert r["ok"] is False and "components" in r["error"]
    r = build_jatos_study(str(tmp_path / "src"), str(tmp_path / "o.jzip"), adopt_from=str(folder),
                          components=[{"title": "Consent", "html_file_path": "consent.html"},
                                      {"title": "Survey", "html_file_path": "survey.html"}])
    assert r["ok"], r
    assert [c["title"] for c in _jas(tmp_path / "src")["data"]["componentList"]] == ["Consent", "Survey"]


def test_official_example_adopts_and_round_trips(tmp_path):
    """An official example adopted twice: second time is a no-op for identity and build_id."""
    jzip = EXAMPLES / "hello_world.jzip"
    src = tmp_path / "src"
    a = build_jatos_study(str(src), str(tmp_path / "a.jzip"), adopt_from=str(jzip))
    b = build_jatos_study(str(src), str(tmp_path / "b.jzip"), adopt_from=str(jzip))
    assert a["ok"] and b["ok"], (a, b)
    assert a["build_id"] == b["build_id"] and a["sha256"] == b["sha256"]
    assert a["study_uuid"] == "8baf2255-8021-4280-b679-4abfdbc6ae67"


def test_adopt_only_arguments_need_adopt_from(tmp_path):
    r = build_jatos_study(str(make_source(tmp_path / "s")), component_map=[0])
    assert r["ok"] is False and "adopt_from" in r["error"]


def test_study_title_refused_for_existing_source(tmp_path):
    src = make_source(tmp_path / "src")
    r = build_jatos_study(str(src), str(tmp_path / "o.jzip"), adopt_from=str(native_export(tmp_path / "v.jzip")),
                          study_title="Other")
    assert r["ok"] is False and "title is kept" in r["error"]


# ── an export that may belong to another study (openspec: warn-on-foreign-export-and-log-study-identity) ──

def test_export_of_another_study_is_adopted_with_a_notice(tmp_path):
    other = str(uuid.uuid4())
    src = make_source(tmp_path / "src")
    r = build_jatos_study(str(src), str(tmp_path / "o.jzip"),
                          adopt_from=str(native_export(tmp_path / "b.jzip", study_uuid=other)))
    assert r["ok"] is True, "a new uuid per export is normal for lab.js and jsPsych Builder"
    assert _jas(src)["data"]["uuid"] == STUDY_UUID
    assert r["adopt"]["uuid_mismatch"] == {"export": other, "source": STUDY_UUID}
    note = next(n for n in r["adopt"]["notes"] if other in n)
    for text in (STUDY_UUID, "lab.js", "jsPsych Builder", "OSWeb", r["adopt"]["backup_dir"]):
        assert text in note


@pytest.mark.parametrize("same", [STUDY_UUID, STUDY_UUID.upper()])
def test_reexport_of_the_same_study_has_no_notice(tmp_path, same):
    src = make_source(tmp_path / "src")
    r = build_jatos_study(str(src), str(tmp_path / "o.jzip"),
                          adopt_from=str(native_export(tmp_path / "b.jzip", study_uuid=same)))
    assert r["ok"] is True and r["adopt"]["uuid_mismatch"] is None and r["adopt"]["notes"] == []


def test_folder_without_a_study_file_has_no_uuid_notice(tmp_path):
    src = make_source(tmp_path / "src")
    folder = tmp_path / "plain"
    folder.mkdir()
    (folder / "index.html").write_text(WIRED_HTML)
    r = build_jatos_study(str(src), str(tmp_path / "o.jzip"), adopt_from=str(folder))
    assert r["ok"] is True and r["adopt"]["uuid_mismatch"] is None and r["adopt"]["notes"] == []


def test_first_adoption_has_no_uuid_mismatch(tmp_path):
    r = build_jatos_study(str(tmp_path / "new"), str(tmp_path / "o.jzip"),
                          adopt_from=str(native_export(tmp_path / "b.jzip")))
    assert r["ok"] is True and r["adopt"]["uuid_mismatch"] is None


def test_seeded_adoption_reports_the_mismatch_once(tmp_path):
    other = str(uuid.uuid4())
    seed = make_source(tmp_path / "seed")
    r = build_jatos_study(str(tmp_path / "new"), str(tmp_path / "o.jzip"), seed_from=str(seed),
                          adopt_from=str(native_export(tmp_path / "b.jzip", study_uuid=other)))
    assert r["ok"] is True, r
    assert r["adopt"]["uuid_mismatch"] == {"export": other, "source": STUDY_UUID}
    assert sum(other in n for n in r["adopt"]["notes"]) == 1
