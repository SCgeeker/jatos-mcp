"""Identity against the server, renewing identity, adopt normalisation, and the delete policy.

openspec: add-jatos-study-toolset, design D12 (identity) and D13 (delete only what has no results).
"""
import json
import zipfile

import pytest

from jatos_mcp import server as srv
from jatos_mcp.adopt import adopt_into_source
from jatos_mcp.build import build_jatos_study
from jatos_mcp.identity import deployer_signal, identity_report
from jatos_mcp.study_source import load_source

from _fake_jatos import FakeJatos
from _study_fixtures import COMP_UUID_A, COMP_UUID_B, STUDY_UUID, WIRED_HTML, make_source

BASE = "http://127.0.0.1:9000"
OTHER_UUID = "9a9a9a9a-0000-4c49-9a52-6f1d2b2c7a10"
BATCH_UUID = "bbbbbbbb-0000-4c49-9a52-6f1d2b2c7a10"


@pytest.fixture
def fake(monkeypatch, tmp_path):
    monkeypatch.setenv("JATOS_ALLOW_DEPLOY", "1")
    monkeypatch.setenv("JATOS_MCP_AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    monkeypatch.delenv("JATOS_ALLOW_DELETE", raising=False)
    return FakeJatos().install(monkeypatch)


@pytest.fixture
def source(tmp_path):
    return make_source(tmp_path / "src")


def writes(fake):
    return [m for m in fake.methods() if m != "GET"]


def audit(tmp_path):
    p = tmp_path / "audit.jsonl"
    return [json.loads(l) for l in p.read_text("utf-8").splitlines()] if p.exists() else []


# ── identity_report: the four combinations ──────────────────────────────────

def _data(**kw):
    d = {"uuid": STUDY_UUID, "title": "Minimal study", "dirName": "minimal",
         "componentList": [{"uuid": COMP_UUID_A, "title": "Task"}],
         "batchList": [{"uuid": BATCH_UUID, "title": "Default"}]}
    d.update(kw)
    return d


def test_combination_new():
    r = identity_report(_data(), [])
    assert r["combination"] == "new" and r["collisions"] == [] and r["online_study"] is None


def test_combination_update():
    r = identity_report(_data(), [{"id": 7, "uuid": STUDY_UUID, "title": "Minimal study",
                                   "components": [{"id": 1, "uuid": COMP_UUID_A}]}])
    assert r["combination"] == "update"
    assert r["components"][0]["status"] == "same_study" and r["collisions"] == []


def test_combination_new_same_title_is_the_reexport_case():
    r = identity_report(_data(), [{"id": 7, "uuid": OTHER_UUID, "title": "minimal STUDY "}])
    assert r["combination"] == "new_same_title"
    assert r["same_title_studies"][0]["id"] == 7 and "seed_from" in " ".join(r["advice"])


def test_combination_update_title_differs_points_at_new_identity():
    r = identity_report(_data(title="Dot density"),
                        [{"id": 7, "uuid": STUDY_UUID, "title": "Binocular rivalry"}])
    assert r["combination"] == "update_title_differs"
    assert "new_identity" in " ".join(r["advice"])


def test_component_and_batch_owned_by_another_study_are_collisions():
    r = identity_report(_data(uuid=OTHER_UUID), [
        {"id": 7, "uuid": STUDY_UUID, "title": "Binocular rivalry",
         "components": [{"id": 1, "uuid": COMP_UUID_A}], "batches": [{"id": 2, "uuid": BATCH_UUID}]}])
    kinds = sorted(c["kind"] for c in r["collisions"])
    assert kinds == ["batch", "component"]
    assert r["collisions"][0]["owners"][0]["id"] == 7
    assert r["components"][0]["status"] == "other_study"


def test_dir_name_used_by_another_study_is_reported():
    r = identity_report(_data(), [{"id": 7, "uuid": OTHER_UUID, "title": "x", "dirName": "minimal"}])
    assert r["dir_name"]["used_by_other_studies"][0]["id"] == 7


def test_deployer_signal_reads_build_id_from_text_or_object():
    comps = [{"uuid": COMP_UUID_A}]
    ours = {"studyInput": json.dumps({"jatos_mcp_build_id": "abc"}),
            "components": [{"uuid": COMP_UUID_A, "active": True}]}
    assert deployer_signal(ours, comps)["possibly_other_deployer"] is False
    native = {"studyInput": None, "components": [{"uuid": COMP_UUID_A, "active": True},
                                                 {"uuid": "x", "title": "native", "active": True}]}
    sig = deployer_signal(native, comps)
    assert sig["possibly_other_deployer"] is True and len(sig["reasons"]) == 2


# ── check_jatos_study_identity (read-only tool) ─────────────────────────────

def test_identity_tool_is_read_only_and_reports_online_components(fake, source):
    s = fake.add_study(STUDY_UUID, title="Minimal study", locked=True, components=[
        {"uuid": COMP_UUID_A, "title": "Task"},
        {"uuid": "old-1", "title": "left over", "active": False},
        {"uuid": "old-2", "title": "has data", "active": False}])
    fake.results[STUDY_UUID] = [("FINISHED", [s["components"][2]["id"]])]
    res = srv.check_jatos_study_identity(BASE, "tok", str(source))
    assert res["ok"] is True and writes(fake) == []
    assert not any("studyCodes" in p for _, p, *_ in fake.log)
    assert res["combination"] == "update" and res["online_study"]["locked"] is True
    assert res["study_id"] == s["id"] and res["run_url"] is None and res["study_results"] == 1
    by_title = {c["title"]: c for c in res["online_components"]}
    assert by_title["Task"]["in_source"] is True
    assert by_title["left over"]["results"] == 0 and "can be deleted" in by_title["left over"]["advice"]
    assert by_title["has data"]["results"] == 1 and "keep it" in by_title["has data"]["advice"]
    assert res["deployer"]["possibly_other_deployer"] is True
    assert "LOCKED" in res["summary"]


def test_identity_tool_for_a_study_that_is_not_online(fake, source):
    res = srv.check_jatos_study_identity(BASE, "tok", str(source))
    assert res["ok"] is True and res["combination"] == "new" and res["study_id"] is None
    assert res["online_components"] is None


def test_list_studies_shows_locked(fake):
    fake.add_study(STUDY_UUID, locked=True)
    assert srv.list_jatos_studies(BASE, "tok")[0]["locked"] is True


# ── import pre-flight: collisions (A1) ──────────────────────────────────────

def test_import_refuses_a_component_uuid_of_another_study_before_upload(fake, tmp_path):
    fake.add_study(OTHER_UUID, title="Binocular rivalry",
                   components=[{"uuid": COMP_UUID_A, "title": "Task"}])
    src = make_source(tmp_path / "dot", data={"title": "Dot density"})
    res = srv.import_jatos_study(BASE, "tok", str(src), str(tmp_path))
    assert res["ok"] is False and writes(fake) == []
    assert COMP_UUID_A in res["error"] and "new_identity" in res["error"]
    assert audit(tmp_path)[-1]["args"]["reason"] == "identity-collision"


def test_fresh_import_refuses_a_batch_uuid_of_another_study(fake, tmp_path):
    other = fake.add_study(OTHER_UUID, title="Binocular rivalry")
    other["batches"] = [{"id": 5, "uuid": BATCH_UUID}]
    src = make_source(tmp_path / "dot", data={"batchList": [{"uuid": BATCH_UUID, "title": "Default"}]})
    res = srv.import_jatos_study(BASE, "tok", str(src), str(tmp_path))
    assert res["ok"] is False and writes(fake) == [] and BATCH_UUID in res["error"]


def test_update_does_not_check_batch_uuids(fake, tmp_path):
    other = fake.add_study(OTHER_UUID, title="Other")
    other["batches"] = [{"id": 5, "uuid": BATCH_UUID}]
    s = fake.add_study(STUDY_UUID, title="Minimal study",
                       components=[{"uuid": COMP_UUID_A, "title": "Task"}])
    s["assets"] = {"index.html": len(WIRED_HTML)}
    src = make_source(tmp_path / "src", data={"batchList": [{"uuid": BATCH_UUID, "title": "Default"}]})
    res = srv.import_jatos_study(BASE, "tok", str(src), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is True, res


def test_overwrite_refusal_says_when_the_title_differs(fake, tmp_path):
    s = fake.add_study(STUDY_UUID, title="Binocular rivalry",
                       components=[{"uuid": COMP_UUID_A, "title": "Task"}])
    s["assets"] = {"index.html": len(WIRED_HTML)}
    src = make_source(tmp_path / "dot", data={"title": "Dot density"})
    res = srv.import_jatos_study(BASE, "tok", str(src), str(tmp_path))
    assert res["ok"] is False and writes(fake) == []
    assert "new_identity" in res["error"] and "上次部署可能不是出自本工具" in res["error"]


def test_import_reports_the_directory_name_jatos_chose(fake, tmp_path, source):
    fake.add_study(OTHER_UUID, title="Other", dirName="minimal")
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    assert res["ok"] is True, res
    assert res["online_dir_name"] == "minimal_2"
    assert any("minimal_2" in n for n in res["notices"])


# ── URL base path (H) ───────────────────────────────────────────────────────

ABS_HTML = WIRED_HTML.replace('src="jatos.js"', 'src="/assets/javascripts/jatos.js"')


def test_absolute_library_path_is_refused_on_a_server_with_a_path_prefix(fake, tmp_path):
    src = make_source(tmp_path / "abs", files={"index.html": ABS_HTML})
    res = srv.import_jatos_study("https://example.org/lab", "tok", str(src), str(tmp_path))
    assert res["ok"] is False and fake.log == []
    assert "index.html" in res["error"] and "/lab/assets/javascripts/jatos.js" in res["error"]


def test_absolute_library_path_is_fine_without_a_prefix(fake, tmp_path):
    src = make_source(tmp_path / "abs", files={"index.html": ABS_HTML})
    assert srv.import_jatos_study(BASE, "tok", str(src), str(tmp_path))["ok"] is True


def test_relative_library_path_is_fine_with_a_prefix(fake, tmp_path, source):
    res = srv.import_jatos_study("https://example.org/lab", "tok", str(source), str(tmp_path))
    assert "路徑前綴" not in str(res.get("error", ""))


# ── new identity (A3) ───────────────────────────────────────────────────────

def test_new_identity_rewrites_the_source_once_and_keeps_a_backup(tmp_path):
    src = make_source(tmp_path / "src", data={"batchList": [{"uuid": BATCH_UUID, "title": "Default"}]})
    res = build_jatos_study(str(src), new_identity=True)
    assert res["ok"] is True, res
    data = load_source(src).data
    assert data["uuid"] != STUDY_UUID and data["componentList"][0]["uuid"] != COMP_UUID_A
    assert data["batchList"][0]["uuid"] != BATCH_UUID
    assert res["study_uuid"] == data["uuid"]                      # the package carries the new one
    m = res["identity"]["renewed"]
    assert m["study"] == {"old": STUDY_UUID, "new": data["uuid"]}
    assert m["components"][0]["old"] == COMP_UUID_A and m["batches"][0]["old"] == BATCH_UUID
    backup = json.loads((tmp_path / "src.identity-backup" / "study.jas").read_text("utf-8"))
    assert backup["data"]["uuid"] == STUDY_UUID
    assert "NEW study" in res["identity"]["note"]
    again = build_jatos_study(str(src))                            # not regenerated at packaging
    assert again["study_uuid"] == data["uuid"] and again["sha256"] == res["sha256"]


def test_new_identity_is_refused_for_a_source_with_errors(tmp_path):
    src = make_source(tmp_path / "src", data={"title": ""})
    before = (src / "study.jas").read_text("utf-8")
    res = build_jatos_study(str(src), new_identity=True)
    assert res["ok"] is False and (src / "study.jas").read_text("utf-8") == before


def test_new_identity_on_first_adoption_but_never_with_a_seed(tmp_path):
    export = make_source(tmp_path / "export")
    res = adopt_into_source(tmp_path / "mine", export, new_identity=True)
    assert res["study_uuid"] != STUDY_UUID and res["component_uuids"] != [COMP_UUID_A]
    assert res["identity_renewed"]["study"]["old"] == STUDY_UUID
    out = build_jatos_study(str(tmp_path / "other"), adopt_from=str(export),
                            seed_from=str(export), new_identity=True)
    assert out["ok"] is False and "seed_from" in out["error"]
    later = build_jatos_study(str(tmp_path / "mine"), adopt_from=str(export), new_identity=True)
    assert later["ok"] is False and "created" in later["error"]


def test_renewed_source_imports_as_a_separate_study(fake, tmp_path):
    first = fake.add_study(STUDY_UUID, title="Binocular rivalry",
                           components=[{"uuid": COMP_UUID_A, "title": "Task"}])
    src = make_source(tmp_path / "dot", data={"title": "Dot density"})
    assert build_jatos_study(str(src), new_identity=True)["ok"] is True
    res = srv.import_jatos_study(BASE, "tok", str(src), str(tmp_path))
    assert res["ok"] is True, res
    assert res["study_id"] != first["id"] and len(fake.studies) == 2
    assert fake.studies[first["id"]]["title"] == "Binocular rivalry"


# ── adopt normalisation (B, E, F) ───────────────────────────────────────────

def _zip_source(src_dir, zip_path, prefix=""):
    with zipfile.ZipFile(zip_path, "w") as zf:
        for p in sorted(src_dir.rglob("*")):
            if p.is_file():
                # ZipFile.write strips a leading "/" itself; a raw ZipInfo keeps it
                zf.writestr(zipfile.ZipInfo(prefix + p.relative_to(src_dir).as_posix()), p.read_bytes())
    return zip_path


def test_adopt_takes_leading_slash_entries_as_relative(tmp_path):
    z = _zip_source(make_source(tmp_path / "export"), tmp_path / "slash.jzip", prefix="/")
    with zipfile.ZipFile(z) as zf:
        assert all(n.startswith("/") for n in zf.namelist())
    res = adopt_into_source(tmp_path / "mine", z)
    assert res["study_uuid"] == STUDY_UUID
    assert (tmp_path / "mine" / "minimal" / "index.html").is_file()
    assert any("started with '/'" in n for n in res["notes"])
    built = build_jatos_study(str(tmp_path / "mine"))
    with zipfile.ZipFile(built["jzip_path"]) as zf:
        assert not any(n.startswith("/") for n in zf.namelist())


def test_adopt_still_refuses_an_entry_that_escapes(tmp_path):
    z = tmp_path / "evil.jzip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("../outside.txt", "x")
        zf.writestr("study.jas", "{}")
    with pytest.raises(Exception) as e:
        adopt_into_source(tmp_path / "mine", z)
    assert "outside the archive" in str(e.value) and not (tmp_path / "outside.txt").exists()


def test_adopt_rewrites_an_object_study_input_as_text(tmp_path):
    export = make_source(tmp_path / "export", data={"studyInput": {"a": 1}})
    res = adopt_into_source(tmp_path / "mine", export)
    data = load_source(tmp_path / "mine").data
    assert json.loads(data["studyInput"]) == {"a": 1} and isinstance(data["studyInput"], str)
    assert res["inputs_converted_to_text"] == ["study studyInput"]
    assert build_jatos_study(str(tmp_path / "mine"))["ok"] is True


def test_adopt_warns_about_a_generic_directory_name(tmp_path):
    export = make_source(tmp_path / "export", data={"dirName": "study"})
    res = adopt_into_source(tmp_path / "mine", export)
    assert any("generic" in n for n in res["notes"])


# ── delete: only what has no results (D13) ──────────────────────────────────

@pytest.fixture
def can_delete(monkeypatch):
    monkeypatch.setenv("JATOS_ALLOW_DELETE", "1")


def test_delete_needs_its_own_gate(fake):
    s = fake.add_study(STUDY_UUID)
    res = srv.delete_jatos_study(BASE, "tok", s["id"], STUDY_UUID)   # JATOS_ALLOW_DEPLOY=1 is set
    assert res["ok"] is False and fake.log == [] and "JATOS_ALLOW_DELETE" in res["error"]
    res = srv.delete_jatos_component(BASE, "tok", s["id"], 1, "x")
    assert res["ok"] is False and fake.log == []


def test_delete_study_without_results(fake, can_delete, tmp_path):
    s = fake.add_study(STUDY_UUID, title="test study")
    res = srv.delete_jatos_study(BASE, "tok", s["id"], STUDY_UUID)
    assert res["ok"] is True and res["deleted"] is True and res["verified_absent"] is True
    assert s["id"] not in fake.studies and writes(fake) == ["DELETE"]
    last = audit(tmp_path)[-1]
    assert last["event"] == "deleted" and last["args"]["title"] == "test study"
    assert last["args"]["token"] == "***"


@pytest.mark.parametrize("results", [["FINISHED"], ["PRE"], ["STARTED", "FAIL"]])
def test_delete_study_with_any_result_is_refused(fake, can_delete, results):
    s = fake.add_study(STUDY_UUID, results=results)
    res = srv.delete_jatos_study(BASE, "tok", s["id"], STUDY_UUID)
    assert res["ok"] is False and writes(fake) == [] and s["id"] in fake.studies
    assert f"{len(results)} 筆結果" in res["error"]


@pytest.mark.parametrize("fail", ["meta", "meta_shape", "props", "list"])
def test_delete_study_fails_closed_when_it_cannot_read(fake, can_delete, fail):
    s = fake.add_study(STUDY_UUID)
    fake.fail.add(fail)
    res = srv.delete_jatos_study(BASE, "tok", s["id"], STUDY_UUID)
    assert res["ok"] is False and writes(fake) == [] and s["id"] in fake.studies


def test_delete_study_needs_id_and_uuid_to_agree(fake, can_delete):
    s = fake.add_study(STUDY_UUID)
    assert srv.delete_jatos_study(BASE, "tok", s["id"], OTHER_UUID)["ok"] is False
    assert srv.delete_jatos_study(BASE, "tok", s["id"], "")["ok"] is False
    assert srv.delete_jatos_study(BASE, "tok", 0, STUDY_UUID)["ok"] is False
    assert writes(fake) == [] and s["id"] in fake.studies


def test_delete_locked_study_is_refused(fake, can_delete):
    s = fake.add_study(STUDY_UUID, locked=True)
    res = srv.delete_jatos_study(BASE, "tok", s["id"], STUDY_UUID)
    assert res["ok"] is False and writes(fake) == [] and "鎖定" in res["error"]


def _with_components(fake, **kw):
    s = fake.add_study(STUDY_UUID, components=[
        {"uuid": COMP_UUID_A, "title": "Task"},
        {"uuid": COMP_UUID_B, "title": "left over", "active": False}], **kw)
    return s, s["components"][0], s["components"][1]


def test_delete_inactive_component_without_results(fake, can_delete, tmp_path):
    s, live, old = _with_components(fake)
    fake.results[STUDY_UUID] = [("FINISHED", [live["id"]])]       # results of ANOTHER component
    res = srv.delete_jatos_component(BASE, "tok", s["id"], old["id"], COMP_UUID_B)
    assert res["ok"] is True and res["deleted"] is True and res["verified_absent"] is True
    assert [c["uuid"] for c in fake.studies[s["id"]]["components"]] == [COMP_UUID_A]
    assert audit(tmp_path)[-1]["event"] == "deleted"


def test_delete_component_with_results_is_refused(fake, can_delete):
    s, live, old = _with_components(fake)
    fake.results[STUDY_UUID] = [("FINISHED", [old["id"]])]
    res = srv.delete_jatos_component(BASE, "tok", s["id"], old["id"], COMP_UUID_B)
    assert res["ok"] is False and writes(fake) == [] and "1 筆結果" in res["error"]


def test_delete_active_component_needs_confirmation(fake, can_delete):
    s, live, old = _with_components(fake)
    res = srv.delete_jatos_component(BASE, "tok", s["id"], live["id"], COMP_UUID_A)
    assert res["ok"] is False and writes(fake) == [] and "confirm_active" in res["error"]
    res = srv.delete_jatos_component(BASE, "tok", s["id"], live["id"], COMP_UUID_A, confirm_active=True)
    assert res["ok"] is True


@pytest.mark.parametrize("fail", ["meta", "meta_shape", "props"])
def test_delete_component_fails_closed_when_it_cannot_read(fake, can_delete, fail):
    s, live, old = _with_components(fake)
    fake.fail.add(fail)
    res = srv.delete_jatos_component(BASE, "tok", s["id"], old["id"], COMP_UUID_B)
    assert res["ok"] is False and writes(fake) == []


def test_delete_component_needs_matching_uuid_and_unlocked_study(fake, can_delete):
    s, live, old = _with_components(fake, locked=True)
    assert srv.delete_jatos_component(BASE, "tok", s["id"], old["id"], COMP_UUID_A)["ok"] is False
    res = srv.delete_jatos_component(BASE, "tok", s["id"], old["id"], COMP_UUID_B)
    assert res["ok"] is False and "鎖定" in res["error"] and writes(fake) == []


def test_import_still_never_deletes(fake, can_delete, tmp_path, source):
    s = fake.add_study(STUDY_UUID, title="Minimal study",
                       components=[{"uuid": COMP_UUID_A, "title": "Task"}])
    s["assets"] = {"index.html": len(WIRED_HTML)}
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is True and "DELETE" not in fake.methods()


def test_cli_has_identity_check_and_new_identity_but_no_delete(tmp_path, capsys):
    from jatos_mcp import cli
    cmds = cli.build_parser()._subparsers._group_actions[0].choices
    assert "check-identity" in cmds and not any("delete" in c for c in cmds)
    src = make_source(tmp_path / "src")
    assert cli.main(["build", str(src), "--new-identity"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["identity"]["renewed"]["study"]["old"] == STUDY_UUID
