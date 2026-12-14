"""Findings of the local JATOS 3.11.2 verification (2026-12-14), folded into PR #2:

1. The first adoption of a study that is already online minted its own component uuid, so the
   first import added a component.  Fix: seed the source from the study's JATOS export
   (export_jatos_study -> build_jatos_study(adopt_from=..., seed_from=...)).
2. An overwrite import replaces the online study input wholesale.  Fix: check_jatos_study_input
   compares server and source before an import and can write the server value back.
"""
import json
import zipfile

import httpx
import pytest

from jatos_mcp import server as srv
from jatos_mcp.build import build_jatos_study
from jatos_mcp.study_source import BUILD_ID_KEY

from _study_fixtures import COMP_UUID_A, STUDY_UUID, WIRED_HTML, make_source

URL = "http://127.0.0.1:9000"
ONLINE_COMP_UUID = "aaaaaaaa-0000-4000-8000-000000000001"


def _jas(src):
    return json.loads(next(src.glob("*.jas")).read_text("utf-8"))


def jatos_export(path, *, study_uuid=STUDY_UUID, comp_uuid=ONLINE_COMP_UUID, study_input='{"n":3}'):
    """What GET /jatos/api/v1/studies/{id} returns for an online OSWeb study."""
    jas = {"version": "3", "data": {
        "uuid": study_uuid, "title": "Online title", "description": "", "groupStudy": False,
        "dirName": study_uuid, "comments": None, "studyInput": study_input,
        "endRedirectUrl": "https://app.prolific.com/submissions/complete?cc=X",
        "componentList": [{"uuid": comp_uuid, "title": "OSWeb experiment", "htmlFilePath": "old.html",
                           "reloadable": True, "active": True, "comments": None, "componentInput": None}],
        "batchList": [{"title": "Default", "allowedWorkerTypes": ["GeneralMultiple"]}]}}
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("jatos_study.jas", json.dumps(jas))
        zf.writestr(f"{study_uuid}/old.html", WIRED_HTML)
    return path


def osweb_export(path, *, study_uuid=STUDY_UUID, html="new.html"):
    """OSWeb native export: keeps study uuid, no component uuid, studyInput null."""
    jas = {"version": "3", "data": {
        "uuid": study_uuid, "title": "Experiment", "groupStudy": False, "dirName": study_uuid,
        "comments": "OSWeb JZIP Format v1", "jsonData": None,
        "componentList": [{"title": "OSWeb experiment", "htmlFilePath": html, "reloadable": False,
                           "active": True, "jsonData": '{"subject": "0"}'}],
        "batchList": []}}
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("info.jas", json.dumps(jas))
        zf.writestr(f"{study_uuid}/{html}", WIRED_HTML)
    return path


# ── 1. seed_from ──────────────────────────────────────────────────────────────

def test_first_adopt_without_seed_says_how_to_keep_online_identity(tmp_path):
    r = build_jatos_study(str(tmp_path / "src"), str(tmp_path / "o.jzip"),
                          adopt_from=str(osweb_export(tmp_path / "e.jzip")))
    assert r["ok"], r
    assert any("seed_from" in n for n in r["adopt"]["notes"])


def test_seeded_first_adopt_keeps_online_component_uuid(tmp_path):
    seed = jatos_export(tmp_path / "online.jzip")
    src = tmp_path / "src"
    r = build_jatos_study(str(src), str(tmp_path / "o.jzip"),
                          adopt_from=str(osweb_export(tmp_path / "e.jzip")), seed_from=str(seed))
    assert r["ok"], r
    data = _jas(src)["data"]
    c = data["componentList"][0]
    assert c["uuid"] == ONLINE_COMP_UUID                      # not minted: the import pairs it
    assert c["htmlFilePath"] == "new.html" and c["reloadable"] is True
    assert data["title"] == "Online title"
    assert json.loads(data["studyInput"]) == {"n": 3}          # online study input kept
    assert data["endRedirectUrl"].endswith("cc=X")
    assert r["adopt"]["identity_created"] == [] and r["adopt"]["seeded_from"] == str(seed)
    assert r["adopt"]["notes"] == []
    assert r["adopt"]["backup_dir"] is None
    assert r["component_uuids"] == [ONLINE_COMP_UUID]


def test_seed_with_foreign_export_uuid_is_noted(tmp_path):
    other = "bbbbbbbb-0000-4000-8000-000000000002"
    r = build_jatos_study(str(tmp_path / "src"), str(tmp_path / "o.jzip"),
                          adopt_from=str(osweb_export(tmp_path / "e.jzip", study_uuid=other)),
                          seed_from=str(jatos_export(tmp_path / "online.jzip")))
    assert r["ok"], r
    assert _jas(tmp_path / "src")["data"]["uuid"] == STUDY_UUID
    assert any(other in n for n in r["adopt"]["notes"])


def test_seed_only_on_first_adoption(tmp_path):
    src = make_source(tmp_path / "src")
    r = build_jatos_study(str(src), str(tmp_path / "o.jzip"),
                          adopt_from=str(osweb_export(tmp_path / "e.jzip")),
                          seed_from=str(jatos_export(tmp_path / "online.jzip")))
    assert r["ok"] is False and "seed_from only applies" in r["error"]


def test_seed_must_carry_identity(tmp_path):
    bad = osweb_export(tmp_path / "not_a_jatos_export.jzip")  # no component uuid
    r = build_jatos_study(str(tmp_path / "src"), str(tmp_path / "o.jzip"),
                          adopt_from=str(osweb_export(tmp_path / "e.jzip")), seed_from=str(bad))
    assert r["ok"] is False and "seed_from must be the study's own JATOS export" in r["error"]
    assert not (tmp_path / "src").exists()


def test_seed_needs_adopt_from(tmp_path):
    r = build_jatos_study(str(make_source(tmp_path / "s")), seed_from=str(tmp_path / "x.jzip"))
    assert r["ok"] is False and "adopt_from" in r["error"]


# ── fake server for the two network tools ─────────────────────────────────────

class _Resp:
    def __init__(self, status=200, body=None, content=b""):
        self.status_code = status
        self._body = body
        self.text = json.dumps(body) if body is not None else ""
        self.content = content or self.text.encode()
        self.headers = {}

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(str(self.status_code), request=None, response=self)


@pytest.fixture
def server(monkeypatch, tmp_path):
    state = {"studies": [{"id": 7, "uuid": STUDY_UUID, "title": "Online title"}],
             "studyInput": {"n": 3, BUILD_ID_KEY: "0123456789ab"},
             "export": jatos_export(tmp_path / "server_side.jzip").read_bytes(), "calls": []}

    def get(url, **kw):
        state["calls"].append(("GET", url))
        if url.endswith("/jatos/api/v1/studies/properties"):
            return _Resp(body={"data": state["studies"]})
        if url.endswith("/jatos/api/v1/studies/7/properties"):
            data = {"id": 7, "uuid": STUDY_UUID}
            if state["studyInput"] is not None:
                data["studyInput"] = state["studyInput"]
            return _Resp(body={"data": data})
        if url.endswith("/jatos/api/v1/studies/7"):
            return _Resp(content=state["export"])
        return _Resp(404, body={"message": "no route"})

    def forbidden(*a, **k):
        pytest.fail("only GET is allowed")

    monkeypatch.setattr(httpx, "get", get)
    for name in ("post", "patch", "delete", "put"):
        monkeypatch.setattr(httpx, name, forbidden)
    return state


def test_export_jatos_study_downloads_and_seeds(server, tmp_path):
    r = srv.export_jatos_study(URL, "tok", STUDY_UUID, str(tmp_path / "seed.jzip"))
    assert r["ok"], r
    assert r["study_id"] == 7 and r["study_uuid"] == STUDY_UUID and r["run_url"] is None
    assert r["jatos_gui_url"].endswith("#study/7")
    assert zipfile.is_zipfile(r["jzip_path"])
    b = build_jatos_study(str(tmp_path / "src"), str(tmp_path / "o.jzip"),
                          adopt_from=str(osweb_export(tmp_path / "e.jzip")), seed_from=r["jzip_path"])
    assert b["ok"] and b["component_uuids"] == [ONLINE_COMP_UUID]


def test_export_unknown_study(server, tmp_path):
    r = srv.export_jatos_study(URL, "tok", "nope", str(tmp_path / "x.jzip"))
    assert r["ok"] is False and r["study_id"] is None


def test_study_input_same_ignores_build_id(server, tmp_path):
    src = make_source(tmp_path / "s", data={"studyInput": '{"n":3}'})
    r = srv.check_jatos_study_input(URL, "tok", str(src))
    assert r["ok"] and r["same"] is True and r["study_id"] == 7


def test_study_input_difference_is_listed(server, tmp_path):
    server["studyInput"] = {"n": 5, "extra": True}
    src = make_source(tmp_path / "s", data={"studyInput": '{"n":3,"mine":1}'})
    r = srv.check_jatos_study_input(URL, "tok", str(src))
    assert r["ok"] and r["same"] is False and r["written_back"] is False
    assert (r["changed"], r["only_on_server"], r["only_in_source"]) == (["n"], ["extra"], ["mine"])
    assert json.loads(_jas(src)["data"]["studyInput"]) == {"n": 3, "mine": 1}  # untouched


def test_write_back_copies_server_value_without_build_id(server, tmp_path):
    server["studyInput"] = {"n": 5, BUILD_ID_KEY: "0123456789ab"}
    src = make_source(tmp_path / "s", data={"studyInput": None, "jsonData": None})
    r = srv.check_jatos_study_input(URL, "tok", str(src), write_back=True)
    assert r["ok"] and r["written_back"] is True
    data = _jas(src)["data"]
    assert json.loads(data["studyInput"]) == {"n": 5} and "jsonData" not in data
    again = srv.check_jatos_study_input(URL, "tok", str(src))
    assert again["same"] is True


def test_empty_forms_are_equal(server, tmp_path):
    server["studyInput"] = None  # absent from the properties response
    src = make_source(tmp_path / "s", data={"studyInput": "{}"})
    assert srv.check_jatos_study_input(URL, "tok", str(src))["same"] is True


def test_array_study_input_compared_as_value(server, tmp_path):
    server["studyInput"] = [1, 2]
    src = make_source(tmp_path / "s", data={"studyInput": "[1,2,3]"})
    r = srv.check_jatos_study_input(URL, "tok", str(src))
    assert r["same"] is False and "changed" not in r


def test_study_not_online_yet(server, tmp_path):
    server["studies"] = []
    r = srv.check_jatos_study_input(URL, "tok", str(make_source(tmp_path / "s")))
    assert r["ok"] and r["same"] is True and r["server_study_exists"] is False


def test_unreadable_source(server, tmp_path):
    r = srv.check_jatos_study_input(URL, "tok", str(tmp_path / "missing"))
    assert r["ok"] is False and "cannot read" in r["error"]


def test_seed_with_inactive_components_pairs_with_active_ones(tmp_path):
    """Local JATOS 3.11.2 (study 193): the seed had 1 active + 3 inactive components left by
    earlier native imports; the OSWeb export has 1.  Pair with the active one, no map needed."""
    seed = tmp_path / "online.jzip"
    jatos_export(seed)
    with zipfile.ZipFile(seed) as zf:
        jas = json.loads(zf.read("jatos_study.jas"))
        files = {n: zf.read(n) for n in zf.namelist() if not n.endswith("jas")}
    live = jas["data"]["componentList"][0]
    stale = [{**live, "uuid": f"cccccccc-0000-4000-8000-00000000000{i}", "active": False,
              "htmlFilePath": "old.html", "title": f"stale {i}"} for i in range(3)]
    jas["data"]["componentList"] = [stale[0], stale[1], live, stale[2]]
    with zipfile.ZipFile(seed, "w") as zf:
        zf.writestr("jatos_study.jas", json.dumps(jas))
        for n, b in files.items():
            zf.writestr(n, b)
    r = build_jatos_study(str(tmp_path / "src"), str(tmp_path / "o.jzip"),
                          adopt_from=str(osweb_export(tmp_path / "e.jzip")), seed_from=str(seed))
    assert r["ok"], r
    assert r["component_uuids"] == [ONLINE_COMP_UUID]
    assert r["adopt"]["dropped_source_components"] == ["stale 0", "stale 1", "stale 2"]
