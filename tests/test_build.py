"""build_jatos_study: deterministic packaging that changes nothing but the build identifier
(openspec: add-jatos-study-toolset, spec jatos-study, tasks 4.1-4.3)."""
import hashlib
import json
import zipfile

from jatos_mcp.build import build_jatos_study
from jatos_mcp.study_source import BUILD_ID_KEY

from _study_fixtures import COMP_UUID_A, make_source


def _jas_of(jzip):
    with zipfile.ZipFile(jzip) as zf:
        name = next(n for n in zf.namelist() if n.endswith(".jas"))
        return json.loads(zf.read(name))


def test_build_writes_jzip_with_jas_and_assets(tmp_path):
    src = make_source(tmp_path / "s", files={"index.html": "<script src='jatos.js'></script>",
                                             "img/a.png": "png", "empty/.keep": ""})
    (src / "minimal" / "really_empty").mkdir()
    r = build_jatos_study(str(src), str(tmp_path / "out" / "study.jzip"))
    assert r["ok"] is True, r
    names = zipfile.ZipFile(r["jzip_path"]).namelist()
    assert names[0] == "study.jas"
    assert "minimal/" in names and "minimal/really_empty/" in names  # empty dirs survive
    assert {"minimal/index.html", "minimal/img/a.png", "minimal/empty/.keep"} <= set(names)
    assert r["study_uuid"] == "5f0e7c1e-3a7b-4c49-9a52-6f1d2b2c7a10"
    assert r["component_uuids"] == [COMP_UUID_A]
    assert r["sha256"] == hashlib.sha256(open(r["jzip_path"], "rb").read()).hexdigest()


def test_default_out_path_is_next_to_source(tmp_path):
    src = make_source(tmp_path / "my-study")
    r = build_jatos_study(str(src))
    assert r["ok"] and r["jzip_path"] == str((tmp_path / "my-study.jzip").resolve())


def test_repeated_build_is_byte_identical(tmp_path):
    src = make_source(tmp_path / "s")
    a = build_jatos_study(str(src), str(tmp_path / "a.jzip"))
    # touching mtimes must not matter
    for p in (src / "minimal").iterdir():
        p.touch()
    b = build_jatos_study(str(src), str(tmp_path / "b.jzip"))
    assert a["sha256"] == b["sha256"]
    assert open(tmp_path / "a.jzip", "rb").read() == open(tmp_path / "b.jzip", "rb").read()


def test_build_id_changes_with_one_byte(tmp_path):
    src = make_source(tmp_path / "s")
    a = build_jatos_study(str(src), str(tmp_path / "a.jzip"))
    p = src / "minimal" / "index.html"
    p.write_text(p.read_text() + " ")
    b = build_jatos_study(str(src), str(tmp_path / "b.jzip"))
    assert a["build_id"] != b["build_id"] and len(a["build_id"]) == 12


def test_build_id_changes_with_jas_content(tmp_path):
    a = build_jatos_study(str(make_source(tmp_path / "s")), str(tmp_path / "a.jzip"))
    b = build_jatos_study(str(make_source(tmp_path / "t", data={"title": "Renamed"})),
                          str(tmp_path / "b.jzip"))
    assert a["build_id"] != b["build_id"]


def test_build_id_is_in_study_input_and_response(tmp_path):
    src = make_source(tmp_path / "s", data={"studyInput": '{"conditions":["a","b"]}'})
    r = build_jatos_study(str(src), str(tmp_path / "a.jzip"))
    si = json.loads(_jas_of(r["jzip_path"])["data"]["studyInput"])
    assert si == {"conditions": ["a", "b"], BUILD_ID_KEY: r["build_id"]}


def test_legacy_jsondata_alias_is_used_in_place(tmp_path):
    src = make_source(tmp_path / "s", data={"studyInput": None, "jsonData": None})
    jas = json.loads((src / "study.jas").read_text())
    del jas["data"]["studyInput"]
    (src / "study.jas").write_text(json.dumps(jas))
    r = build_jatos_study(str(src), str(tmp_path / "a.jzip"))
    data = _jas_of(r["jzip_path"])["data"]
    assert "studyInput" not in data
    assert json.loads(data["jsonData"]) == {BUILD_ID_KEY: r["build_id"]}


def test_empty_duplicate_alias_is_dropped_so_jackson_cannot_null_the_id(tmp_path):
    src = make_source(tmp_path / "s", data={"studyInput": None, "jsonData": None})
    r = build_jatos_study(str(src), str(tmp_path / "a.jzip"))
    data = _jas_of(r["jzip_path"])["data"]
    assert "jsonData" not in data and BUILD_ID_KEY in json.loads(data["studyInput"])


def test_non_object_study_input_is_refused(tmp_path):
    src = make_source(tmp_path / "s", data={"studyInput": "[1,2,3]"})
    r = build_jatos_study(str(src), str(tmp_path / "a.jzip"))
    assert r["ok"] is False and "list" in r["error"] and BUILD_ID_KEY in r["error"]
    assert not (tmp_path / "a.jzip").exists()


def test_refuses_source_with_errors_and_never_invents_identity(tmp_path):
    src = make_source(tmp_path / "s", data={"uuid": None})
    r = build_jatos_study(str(src), str(tmp_path / "a.jzip"))
    assert r["ok"] is False and "uuid" in r["error"]
    assert not (tmp_path / "a.jzip").exists()


def test_refuses_out_path_inside_assets(tmp_path):
    src = make_source(tmp_path / "s")
    r = build_jatos_study(str(src), str(src / "minimal" / "x.jzip"))
    assert r["ok"] is False and "inside the study assets" in r["error"]


def test_refuses_non_jzip_suffix(tmp_path):
    r = build_jatos_study(str(make_source(tmp_path / "s")), str(tmp_path / "a.zip"))
    assert r["ok"] is False and ".jzip" in r["error"]


def test_unpack_and_rebuild_is_stable(tmp_path):
    src = make_source(tmp_path / "s", data={"studyInput": '{"a": 1}'})
    first = build_jatos_study(str(src), str(tmp_path / "a.jzip"))
    unpacked = tmp_path / "u"
    zipfile.ZipFile(first["jzip_path"]).extractall(unpacked)
    second = build_jatos_study(str(unpacked), str(tmp_path / "b.jzip"))
    assert second["build_id"] == first["build_id"]
    assert second["sha256"] == first["sha256"]


def test_top_level_extra_files_are_not_packaged(tmp_path):
    src = make_source(tmp_path / "s")
    (src / "notes.txt").write_text("private")
    r = build_jatos_study(str(src), str(tmp_path / "a.jzip"))
    assert r["ok"] and "notes.txt" not in zipfile.ZipFile(r["jzip_path"]).namelist()
    assert any(w["code"] == "TOP_LEVEL_FILE_IGNORED" for w in r["warnings"])


def test_never_raises(tmp_path):
    r = build_jatos_study(str(tmp_path / "missing"))
    assert r["ok"] is False and "error" in r


def test_single_dir_with_other_name_is_packaged_under_dirname(tmp_path):
    """jsPsych Builder 4.4.0: dirName "experiment_0.1.0", zip folder "experiment"."""
    src = make_source(tmp_path / "s", data={"dirName": "experiment_0.1.0"}, dir_name="experiment")
    r = build_jatos_study(str(src), str(tmp_path / "a.jzip"))
    assert r["ok"], r
    names = zipfile.ZipFile(r["jzip_path"]).namelist()
    assert "experiment_0.1.0/index.html" in names and not any(n.startswith("experiment/") for n in names)
