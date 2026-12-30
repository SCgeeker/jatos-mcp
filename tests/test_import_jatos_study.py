"""import_jatos_study: generalised deployment (add-jatos-study-toolset tasks section 6).

Covers what opensesame-mcp's deferred import tests covered (gates, zero-write refusals,
in-place update, preserved online settings, link, audit) on a study source directory, plus
what is new here: the converted-source gate, the same-title gate, multi-component pairing,
and study input ownership.
"""
import io
import json
import zipfile

import pytest

from jatos_mcp import server as srv

from _fake_jatos import FakeJatos
from _study_fixtures import COMP_UUID_A, COMP_UUID_B, STUDY_UUID, WIRED_HTML, make_source

BASE = "http://127.0.0.1:9000"
COMP_UUID_C = "0b1f6c2d-3333-4c49-9a52-6f1d2b2c7a10"


@pytest.fixture
def fake(monkeypatch, tmp_path):
    monkeypatch.setenv("JATOS_ALLOW_DEPLOY", "1")
    monkeypatch.setenv("JATOS_MCP_AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    return FakeJatos().install(monkeypatch)


@pytest.fixture
def source(tmp_path):
    return make_source(tmp_path / "src")


def two_components(tmp_path, **data):
    comps = [
        {"uuid": COMP_UUID_A, "title": "Consent", "htmlFilePath": "consent.html",
         "reloadable": False, "active": True, "componentInput": None},
        {"uuid": COMP_UUID_B, "title": "Task", "htmlFilePath": "task.html",
         "reloadable": False, "active": True, "componentInput": None},
    ]
    return make_source(tmp_path / "src2", data={"componentList": comps, **data},
                       files={"consent.html": WIRED_HTML, "task.html": WIRED_HTML})


def writes(fake):
    return [m for m in fake.methods() if m != "GET"]


def audit(tmp_path):
    p = tmp_path / "audit.jsonl"
    return [json.loads(l) for l in p.read_text("utf-8").splitlines()] if p.exists() else []


def online(fake, **kw):
    """A study already on the server with the minimal source's identity."""
    kw.setdefault("title", "Minimal study")
    kw.setdefault("components", [{"uuid": COMP_UUID_A, "title": "Task"}])
    s = fake.add_study(STUDY_UUID, **kw)
    s["assets"] = {"index.html": len(WIRED_HTML)}
    return s


# ── gate 1: deployment capability ───────────────────────────────────────────

def test_refused_without_capability_flag_before_any_side_effect(monkeypatch, tmp_path, source):
    monkeypatch.delenv("JATOS_ALLOW_DEPLOY", raising=False)
    monkeypatch.setenv("JATOS_MCP_AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    fake = FakeJatos().install(monkeypatch)
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    assert res["isError"] and res["ok"] is False
    assert "JATOS_ALLOW_DEPLOY" in res["error"]
    assert fake.log == [], "no request at all"
    assert not list(tmp_path.glob("*.jzip")), "no .jzip is created"
    for f in ("study_id", "study_uuid", "run_url", "jatos_gui_url"):
        assert f in res
    assert audit(tmp_path)[-1]["event"] == "refused-capability"


@pytest.mark.parametrize("value", ["0", "yes", ""])
def test_capability_flag_accepts_only_1_or_true(monkeypatch, tmp_path, source, value):
    monkeypatch.setenv("JATOS_ALLOW_DEPLOY", value)
    FakeJatos().install(monkeypatch)
    assert srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))["ok"] is False


# ── gate 2: the source must be converted ────────────────────────────────────

def test_a_jzip_file_is_refused_with_conversion_help(fake, tmp_path):
    raw = tmp_path / "labjs-export.jzip"
    with zipfile.ZipFile(raw, "w") as zf:
        zf.writestr("study.jas", "{}")
    res = srv.import_jatos_study(BASE, "tok", str(raw), str(tmp_path))
    assert res["ok"] is False
    assert "build_jatos_study" in res["error"] and "adopt_from" in res["error"]
    assert fake.log == []
    assert audit(tmp_path)[-1]["event"] == "refused-unconverted"


def test_a_missing_directory_is_refused(fake, tmp_path):
    res = srv.import_jatos_study(BASE, "tok", str(tmp_path / "nope"), str(tmp_path))
    assert res["ok"] is False and fake.log == []


def test_source_without_component_uuid_is_refused_before_any_request(fake, tmp_path):
    src = make_source(tmp_path / "raw", data={"componentList": [
        {"title": "OSWeb experiment", "htmlFilePath": "index.html"}]})
    res = srv.import_jatos_study(BASE, "tok", str(src), str(tmp_path))
    assert res["ok"] is False
    assert "check_jatos_study" in res["error"] and "adopt_from" in res["error"]
    assert fake.log == []
    assert res["study_uuid"] == STUDY_UUID


def test_source_without_study_uuid_is_refused(fake, tmp_path):
    src = make_source(tmp_path / "raw", data={"uuid": None})
    res = srv.import_jatos_study(BASE, "tok", str(src), str(tmp_path))
    assert res["ok"] is False and fake.log == []


def test_other_check_errors_do_not_suggest_adoption(fake, tmp_path):
    """The adoption hint is for a missing uuid only; another error is fixed where it says."""
    src = make_source(tmp_path / "old", data={"studyInput": {"a": 1}})
    res = srv.import_jatos_study(BASE, "tok", str(src), str(tmp_path))
    assert res["ok"] is False and fake.log == []
    assert "INPUT_NOT_TEXT" in res["error"]
    assert "adopt_from" not in res["error"] and "收編" not in res["error"]


def test_omitted_token_is_resolved_from_the_environment(fake, tmp_path, source, monkeypatch):
    """csc 2026-12-15: import may resolve the token so that it need not enter the conversation."""
    monkeypatch.delenv("JATOS_CREDENTIALS_FILE", raising=False)
    monkeypatch.setenv("JATOS_TOKEN", "from-env")
    monkeypatch.setenv("JATOS_URL", BASE)
    res = srv.import_jatos_study(BASE, "", str(source), str(tmp_path))
    assert res["ok"] is True, res
    assert "from-env" not in json.dumps(res)
    last = audit(tmp_path)[-1]
    assert last["args"]["credential_from"] == "env" and "from-env" not in json.dumps(last)


@pytest.mark.parametrize("jatos_url", ["", "https://other.example.org"])
def test_env_token_of_another_server_is_refused_before_any_request(fake, tmp_path, source, monkeypatch, jatos_url):
    monkeypatch.delenv("JATOS_CREDENTIALS_FILE", raising=False)
    monkeypatch.setenv("JATOS_TOKEN", "from-env")
    monkeypatch.setenv("JATOS_URL", jatos_url)
    res = srv.import_jatos_study(BASE, "", str(source), str(tmp_path))
    assert res["ok"] is False and fake.log == []
    assert "JATOS_URL" in res["error"] and "from-env" not in json.dumps(res)
    assert audit(tmp_path)[-1]["args"]["credential_from"] == "none"


def test_no_token_anywhere_is_refused_before_any_request(fake, tmp_path, source, monkeypatch):
    monkeypatch.delenv("JATOS_CREDENTIALS_FILE", raising=False)
    monkeypatch.delenv("JATOS_TOKEN", raising=False)
    res = srv.import_jatos_study(BASE, "", str(source), str(tmp_path))
    assert res["ok"] is False and fake.log == []
    assert "token" in res["error"]
    assert audit(tmp_path)[-1]["args"]["credential_from"] == "none"


def test_resolving_a_token_does_not_open_the_deploy_gate(fake, tmp_path, source, monkeypatch):
    monkeypatch.delenv("JATOS_ALLOW_DEPLOY", raising=False)
    monkeypatch.setenv("JATOS_TOKEN", "from-env")
    monkeypatch.setenv("JATOS_URL", BASE)
    res = srv.import_jatos_study(BASE, "", str(source), str(tmp_path))
    assert res["ok"] is False and fake.log == [] and "JATOS_ALLOW_DEPLOY" in res["error"]


# ── gate 3: fresh import and the same-title gate ────────────────────────────

def test_fresh_import_succeeds_and_returns_identity_and_link(fake, tmp_path, source):
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    assert res["ok"] is True, res
    assert res["study_exists"] is False
    assert res["study_uuid"] == STUDY_UUID and res["study_id"]
    assert res["run_url"] == f"{BASE}/publix/CODE123" and res["study_code"] == "CODE123"
    assert res["jatos_gui_url"] == f"{BASE}/jatos/user#study/{res['study_id']}"
    assert res["components"]["added"] == [{"uuid": COMP_UUID_A, "title": "Task"}]
    assert len(res["build_id"]) == 12
    assert writes(fake) == ["POST"]
    events = [a["event"] for a in audit(tmp_path)]
    assert events == ["deployed"]


def test_403_from_a_study_the_user_cannot_see_hints_at_new_identity(fake, tmp_path, source):
    # cortex, 2026-12-15: an official example's uuid belonged to someone else's study; the identity
    # check could not see it, JATOS refused with 403. The result must point at new_identity.
    fake.fail.add("import403")
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    assert res["ok"] is False and "403" in res["error"]
    assert "new_identity=True" in res["hint"]
    assert writes(fake) == ["POST"]


def test_fresh_import_puts_build_id_in_online_study_input(fake, tmp_path, source):
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    si = json.loads(fake.study_by_uuid(STUDY_UUID)["studyInput"])
    assert si == {"jatos_mcp_build_id": res["build_id"]}


def test_same_title_different_uuid_is_refused_as_unconverted_reexport(fake, tmp_path, source):
    fake.add_study("99999999-0000-4000-8000-000000000000", title="  minimal STUDY ")
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    assert res["ok"] is False
    assert "同標題" in res["error"] and "confirm_new_study" in res["error"]
    assert writes(fake) == []
    last = audit(tmp_path)[-1]
    assert last["event"] == "refused-overwrite" and last["args"]["reason"] == "same-title"


def test_same_title_can_be_confirmed_as_a_new_study(fake, tmp_path, source):
    fake.add_study("99999999-0000-4000-8000-000000000000", title="Minimal study")
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), confirm_new_study=True)
    assert res["ok"] is True and res["study_exists"] is False
    assert len(fake.studies) == 2


def test_existence_check_failure_fails_closed(fake, tmp_path, source):
    fake.fail.add("list")
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    assert res["ok"] is False and "pre-flight" in res["error"]
    assert writes(fake) == []


# ── gate 3: overwrite ───────────────────────────────────────────────────────

def test_overwrite_refused_without_explicit_id_and_says_what_changes(fake, tmp_path, source):
    s = online(fake, results=["FINISHED", "FINISHED", "STARTED"])
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    assert res["ok"] is False
    assert f"overwrite_study_id={s['id']}" in res["error"]
    assert "3 筆結果" in res["error"] and "就地更新" in res["error"]
    assert "沿用 1 個" in res["error"]
    assert writes(fake) == []


def test_overwrite_refused_on_mismatched_id(fake, tmp_path, source):
    s = online(fake)
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path),
                                 overwrite_study_id=s["id"] + 1)
    assert res["ok"] is False and writes(fake) == []


def test_locked_study_is_refused(fake, tmp_path, source):
    s = online(fake, locked=True)
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is False and "鎖定" in res["error"] and writes(fake) == []
    assert audit(tmp_path)[-1]["args"]["reason"] == "locked"


def test_authorised_but_unreadable_detail_fails_closed(fake, tmp_path, source):
    s = online(fake)
    fake.fail.add("props")
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is False and writes(fake) == []


def test_overwrite_with_exact_id_updates_in_place_and_never_deletes(fake, tmp_path, source):
    s = online(fake, results=["FINISHED"])
    comp_id = s["components"][0]["id"]
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is True, res
    assert res["study_exists"] is True and res["study_id"] == s["id"]
    assert "DELETE" not in fake.methods()
    assert [p for m, p, *_ in fake.log if m == "POST"] == ["/jatos/api/v1/study"]
    assert fake.study_by_uuid(STUDY_UUID)["components"][0]["id"] == comp_id, "component reused"
    assert res["components"]["matched"][0]["uuid"] == COMP_UUID_A
    events = [a["event"] for a in audit(tmp_path)]
    assert events[-2:] == ["deployed", "updated-in-place"]
    assert audit(tmp_path)[-1]["args"]["result_count_at_update"] == 1


def test_post_carries_no_keep_flags(fake, tmp_path, source):
    srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    post = next(e for e in fake.log if e[0] == "POST")
    assert not post[2], "no keepProperties / keepAssets query parameters"


# ── multi-component studies ─────────────────────────────────────────────────

def test_multi_component_fresh_import(fake, tmp_path):
    src = two_components(tmp_path)
    res = srv.import_jatos_study(BASE, "tok", str(src), str(tmp_path))
    assert res["ok"] is True, res
    comps = fake.study_by_uuid(STUDY_UUID)["components"]
    assert [c["uuid"] for c in comps] == [COMP_UUID_A, COMP_UUID_B]


def test_multi_component_update_keeps_both_components(fake, tmp_path):
    src = two_components(tmp_path)
    s = fake.add_study(STUDY_UUID, title="Minimal study", components=[
        {"uuid": COMP_UUID_A, "title": "Consent"}, {"uuid": COMP_UUID_B, "title": "Task"}])
    s["assets"] = {"consent.html": len(WIRED_HTML), "task.html": len(WIRED_HTML)}
    ids = [c["id"] for c in s["components"]]
    res = srv.import_jatos_study(BASE, "tok", str(src), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is True, res
    after = fake.study_by_uuid(STUDY_UUID)["components"]
    assert [c["id"] for c in after] == ids and all(c["active"] for c in after)
    assert len(res["components"]["matched"]) == 2
    assert res["components"]["added"] == [] and res["components"]["deactivated"] == []


def test_adding_a_component_needs_no_extra_confirmation(fake, tmp_path):
    src = two_components(tmp_path)
    s = fake.add_study(STUDY_UUID, title="Minimal study", components=[
        {"uuid": COMP_UUID_A, "title": "Consent"}, {"uuid": COMP_UUID_C, "title": "Old"}])
    s["components"][1]["active"] = False
    s["assets"] = {"consent.html": 2 * len(WIRED_HTML)}
    res = srv.import_jatos_study(BASE, "tok", str(src), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is True, res
    assert [c["uuid"] for c in res["components"]["added"]] == [COMP_UUID_B]
    assert res["components"]["deactivated"] == [], "an already inactive component is not news"


def test_deactivating_an_active_online_component_requires_confirmation(fake, tmp_path, source):
    s = online(fake, components=[{"uuid": COMP_UUID_A, "title": "Task"},
                                 {"uuid": COMP_UUID_C, "title": "Extra"}])
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is False
    assert "停用" in res["error"] and COMP_UUID_C in res["error"]
    assert "confirm_content_change" in res["error"]
    assert writes(fake) == []
    assert audit(tmp_path)[-1]["args"]["reason"] == "content-change"

    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path),
                                 overwrite_study_id=s["id"], confirm_content_change=True)
    assert res["ok"] is True, res
    after = {c["uuid"]: c for c in fake.study_by_uuid(STUDY_UUID)["components"]}
    assert after[COMP_UUID_C]["active"] is False, "inactive, not deleted"
    assert [c["uuid"] for c in res["components"]["deactivated"]] == [COMP_UUID_C]
    assert audit(tmp_path)[-1]["args"]["components_deactivated"] == [COMP_UUID_C]


# ── gate 4: study input belongs to the source ───────────────────────────────

def test_online_study_input_edit_blocks_the_update(fake, tmp_path, source):
    s = online(fake, studyInput=json.dumps({"numberOfTrials": 12}))
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is False
    assert "study input" in res["error"] and "numberOfTrials" in res["error"]
    assert "check_jatos_study_input" in res["error"]
    assert writes(fake) == []
    assert json.loads(fake.study_by_uuid(STUDY_UUID)["studyInput"]) == {"numberOfTrials": 12}
    assert audit(tmp_path)[-1]["args"]["reason"] == "study-input"


def test_study_input_difference_is_named_in_the_unauthorised_refusal_too(fake, tmp_path, source):
    online(fake, studyInput=json.dumps({"numberOfTrials": 12}))
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    assert "confirm_study_input_change" in res["error"]


def test_study_input_change_can_be_confirmed_and_source_wins(fake, tmp_path):
    src = make_source(tmp_path / "s", data={"studyInput": json.dumps({"numberOfTrials": 20})})
    s = online(fake, studyInput=json.dumps({"numberOfTrials": 12}))
    res = srv.import_jatos_study(BASE, "tok", str(src), str(tmp_path), overwrite_study_id=s["id"],
                                 confirm_study_input_change=True)
    assert res["ok"] is True, res
    si = json.loads(fake.study_by_uuid(STUDY_UUID)["studyInput"])
    assert si == {"numberOfTrials": 20, "jatos_mcp_build_id": res["build_id"]}
    assert res["study_input_check"]["same"] is False
    assert audit(tmp_path)[-1]["args"]["study_input_replaced"] is True


def test_build_id_alone_is_not_a_study_input_difference(fake, tmp_path, source):
    s = online(fake, studyInput=json.dumps({"jatos_mcp_build_id": "000000000000"}))
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is True, res
    assert res["study_input_check"]["same"] is True


def test_after_write_back_the_update_goes_through(fake, tmp_path, source):
    s = online(fake, studyInput=json.dumps({"numberOfTrials": 12}))
    chk = srv.check_jatos_study_input(BASE, "tok", str(source), write_back=True)
    assert chk["written_back"] is True
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is True, res
    si = json.loads(fake.study_by_uuid(STUDY_UUID)["studyInput"])
    assert si["numberOfTrials"] == 12 and si["jatos_mcp_build_id"] == res["build_id"]


# ── gate 5: content magnitude ───────────────────────────────────────────────

def test_identical_build_reports_identical_and_needs_no_confirmation(fake, tmp_path, source):
    first = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    sid = first["study_id"]
    fake.study_by_uuid(STUDY_UUID)["title"] = "renamed online"   # would trigger if it were compared
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=sid)
    assert res["ok"] is True, res
    assert res["content_check"] == "identical"


def test_title_change_requires_confirmation(fake, tmp_path, source):
    s = online(fake, title="Production study")
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is False and "標題不同" in res["error"] and writes(fake) == []
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"],
                                 confirm_content_change=True)
    assert res["ok"] is True and res["content_check"] == "different"


def test_asset_size_magnitude_requires_confirmation(fake, tmp_path, source):
    s = online(fake)
    s["assets"] = {"index.html": 50 * len(WIRED_HTML)}
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is False and "assets 總大小" in res["error"] and writes(fake) == []


def test_unreadable_online_assets_do_not_block_and_are_stated(fake, tmp_path, source):
    s = online(fake)
    fake.fail.add("structure")
    refused = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    assert "無法取得線上 assets 大小" in refused["error"]
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is True, res


def test_unreadable_result_count_is_stated_never_implied_zero(fake, tmp_path, source):
    online(fake, results=["FINISHED"])
    fake.fail.add("meta")
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    assert "無法取得該 study 目前的結果筆數" in res["error"] and "0 筆" not in res["error"]


# ── settings maintained online survive ──────────────────────────────────────

def test_online_settings_are_carried_in_the_jas(fake, tmp_path, source):
    s = online(fake, endRedirectUrl="https://www.example.org/done?c=1", studyEntryMsg="hello",
               comments="note by researcher", allowPreview=True)
    s["components"][0].update(comments="comp note", reloadable=True)
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is True, res
    after = fake.study_by_uuid(STUDY_UUID)
    assert after["endRedirectUrl"] == "https://www.example.org/done?c=1", "value passed verbatim (www kept)"
    assert after["studyEntryMsg"] == "hello" and after["comments"] == "note by researcher"
    assert after["allowPreview"] is True
    assert after["components"][0]["comments"] == "comp note" and after["components"][0]["reloadable"] is True
    assert "PATCH" not in fake.methods(), "applied by the import itself"
    assert res["write_back_patched"] == []
    assert res["preserved_settings"]["components"][COMP_UUID_A] == {"comments": "comp note", "reloadable": True}
    assert res["end_redirect_url_source"] == "online"


def test_source_files_are_not_modified_by_an_import(fake, tmp_path, source):
    before = (source / "study.jas").read_bytes()
    s = online(fake, endRedirectUrl="https://example.org/x")
    srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"])
    assert (source / "study.jas").read_bytes() == before


def test_settings_jatos_ignores_in_the_jas_fall_back_to_patch(fake, tmp_path, source):
    s = online(fake, endRedirectUrl="https://example.org/x")
    s["components"][0]["reloadable"] = True
    fake.ignore_jas.update({"endRedirectUrl", "reloadable"})
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is True, res
    assert sorted(res["write_back_patched"]) == [f"component[{COMP_UUID_A}].reloadable", "study.endRedirectUrl"]
    after = fake.study_by_uuid(STUDY_UUID)
    assert after["endRedirectUrl"] == "https://example.org/x" and after["components"][0]["reloadable"] is True


def test_failed_fallback_reports_ok_false_and_lists_values(fake, tmp_path, source):
    s = online(fake, endRedirectUrl="https://example.org/x")
    fake.ignore_jas.add("endRedirectUrl")
    fake.fail.add("study_patch")
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is False
    assert "https://example.org/x" in res["error"] and "手動補回" in res["error"]
    assert res["study_id"] == s["id"], "the import itself happened"


def test_end_redirect_url_parameter_fills_blank_only(fake, tmp_path, source):
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path),
                                 end_redirect_url="https://www.prolific.com/x")
    assert res["end_redirect_url_source"] == "parameter"
    s = fake.study_by_uuid(STUDY_UUID)
    assert s["endRedirectUrl"] == "https://www.prolific.com/x"
    s["endRedirectUrl"] = "https://human.example/typed"
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"],
                                 end_redirect_url="https://www.prolific.com/x")
    assert res["end_redirect_url_source"] == "online"
    assert fake.study_by_uuid(STUDY_UUID)["endRedirectUrl"] == "https://human.example/typed"
    assert any("已忽略" in n for n in res["notices"])


# ── client hardening carried over ───────────────────────────────────────────

def test_trailing_slash_and_jatos_suffix_are_absorbed(fake, tmp_path, source):
    res = srv.import_jatos_study(BASE + "/jatos/", "tok", str(source), str(tmp_path))
    assert res["ok"] is True, res
    assert all("//" not in p for _m, p, *_ in fake.log)
    assert res["run_url"].startswith(BASE + "/publix/")


def test_import_error_carries_jatos_body(fake, tmp_path, source):
    fake.fail.add("import")
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    assert res["ok"] is False
    assert "500" in res["error"] and "IO_ERROR" in res["error"]
    assert "DELETE" not in fake.methods()


@pytest.mark.parametrize("wrap", [True, False], ids=["enveloped", "top-level"])
def test_import_reads_the_id_from_either_reply_shape(fake, tmp_path, source, wrap):
    """JATOS 3.11.3 把 study 包在 data 裡，較舊的版本放在頂層。id 取自回應，不靠事後以 uuid 查。"""
    study = {"id": 987654, "uuid": STUDY_UUID}
    fake.import_body = {"apiVersion": "1.1.0", "data": study} if wrap else study
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    assert res["study_id"] == 987654, res


def test_import_resolves_missing_id_by_uuid(fake, tmp_path, source):
    fake.import_body = {"apiVersion": "1.1.0", "data": {"uuid": STUDY_UUID}}
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    assert res["ok"] is True and res["study_id"] == fake.study_by_uuid(STUDY_UUID)["id"]


def test_ok_true_never_ships_without_study_id(fake, tmp_path, source, monkeypatch):
    fake.import_body = {"apiVersion": "1.1.0", "data": {}}
    orig_get = fake.get

    def get(url, params=None, **k):
        if url.endswith("/studies/properties") and "POST" in fake.methods():
            fake.hide_from_list = True
        return orig_get(url, params=params, **k)
    import httpx
    monkeypatch.setattr(httpx, "get", get)
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    assert res["ok"] is False and res["study_id"] is None
    assert "list_jatos_studies" in res["error"]


def test_missing_study_code_yields_null_link_not_a_legacy_one(fake, tmp_path, source, monkeypatch):
    monkeypatch.setattr(srv, "_jatos_study_code", lambda *a, **k: None)
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    assert res["ok"] is True and res["run_url"] is None and res["run_url_error"]
    assert "generalMultiple" not in json.dumps(res)


def test_an_explicit_token_is_used_as_given(fake, tmp_path, source, monkeypatch):
    """An argument wins over the environment (the rule of the read-only tools)."""
    monkeypatch.delenv("JATOS_CREDENTIALS_FILE", raising=False)
    monkeypatch.setenv("JATOS_TOKEN", "jap_from_env")
    monkeypatch.setenv("JATOS_URL", BASE)
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    assert res["ok"] is True, res
    assert audit(tmp_path)[-1]["args"]["credential_from"] == "argument"


def test_audit_redacts_token(fake, tmp_path, source):
    srv.import_jatos_study(BASE, "jap_secret_value", str(source), str(tmp_path))
    text = (tmp_path / "audit.jsonl").read_text("utf-8")
    assert "jap_secret_value" not in text and '"token": "***"' in text


def test_audit_failure_does_not_break_the_tool(fake, tmp_path, source, monkeypatch):
    monkeypatch.setenv("JATOS_MCP_AUDIT_LOG", str(tmp_path / "audit.jsonl" / "impossible"))
    (tmp_path / "audit.jsonl").write_text("", "utf-8")
    assert srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))["ok"] is True


def test_uploaded_archive_is_the_deterministic_build(fake, tmp_path, source):
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    jz = tmp_path / "src.jzip"
    assert jz.exists()
    names = zipfile.ZipFile(io.BytesIO(jz.read_bytes())).namelist()
    assert "study.jas" in names and "minimal/index.html" in names
    built = srv.build_jatos_study(str(source), str(tmp_path / "again.jzip"))
    assert built["build_id"] == res["build_id"]
    assert (tmp_path / "again.jzip").read_bytes() == jz.read_bytes()


# ── the log names the study (openspec: warn-on-foreign-export-and-log-study-identity) ──

def test_fresh_deployment_log_names_the_study(fake, tmp_path, source):
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    args = audit(tmp_path)[-1]["args"]
    assert args["study_uuid"] == STUDY_UUID and args["study_id"] == res["study_id"]


def test_update_log_lines_name_the_study(fake, tmp_path, source):
    s = online(fake)
    res = srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path), overwrite_study_id=s["id"])
    assert res["ok"] is True, res
    lines = audit(tmp_path)
    assert [a["event"] for a in lines] == ["deployed", "updated-in-place"]
    assert all((a["args"]["study_uuid"], a["args"]["study_id"]) == (STUDY_UUID, s["id"]) for a in lines)


def test_refused_update_log_names_its_target(fake, tmp_path, source):
    s = online(fake)
    srv.import_jatos_study(BASE, "tok", str(source), str(tmp_path))
    last = audit(tmp_path)[-1]
    assert last["event"] == "refused-overwrite"
    assert last["args"]["study_uuid"] == STUDY_UUID and last["args"]["study_id"] == s["id"]


def test_refusals_before_the_server_is_asked_carry_the_uuid(fake, tmp_path, source, monkeypatch):
    raw = make_source(tmp_path / "raw", data={"componentList": [{"title": "T", "htmlFilePath": "index.html"}]})
    srv.import_jatos_study(BASE, "tok", str(raw), str(tmp_path))
    monkeypatch.delenv("JATOS_CREDENTIALS_FILE", raising=False)
    monkeypatch.delenv("JATOS_TOKEN", raising=False)
    srv.import_jatos_study(BASE, "", str(source), str(tmp_path))
    lines = audit(tmp_path)
    assert [a["event"] for a in lines] == ["refused-unconverted", "refused-capability"]
    assert all(a["args"]["study_uuid"] == STUDY_UUID for a in lines)
