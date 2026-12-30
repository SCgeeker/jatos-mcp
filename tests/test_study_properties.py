"""Reading the full properties of a study (openspec: add-jatos-properties-read).

Response shapes follow `jatos-api.yaml` 1.1.0 (schemas Study, Component, Batch): arrays are named
`components` and `batches`, inputs are JSON text, members are `{id, username}`.
"""
import json

import httpx
import pytest

from jatos_mcp import cli
from jatos_mcp import properties as props
from jatos_mcp import server as srv

BASE = "http://127.0.0.1:9000"
TOKEN = "jap_FAKE_TOKEN_FOR_TESTS_ONLY"
UUID = "aaaaaaaa-0000-0000-0000-000000000001"

STUDY = {
    "id": 42, "uuid": UUID, "title": "Flanker", "description": "pilot", "locked": False,
    "active": True, "groupStudy": False, "linearStudy": True, "allowPreview": False,
    "groupSessionWriteScope": "ALL", "descriptionHash": "abc",
    "dirName": "flanker", "comments": "c", "studyInput": "{\"n\":3}",
    "endRedirectUrl": "https://example.org/done", "studyEntryMsg": None,
    "members": [{"id": 1, "username": "someone@example.org"}, {"id": 2, "username": "other@example.org"}],
    "components": [
        {"id": 7, "uuid": "c1", "title": "Intro", "htmlFilePath": "intro.html", "reloadable": True,
         "active": True, "comments": None, "componentInput": ""},
        {"id": 8, "uuid": "c2", "title": "Task", "htmlFilePath": "task/index.html", "reloadable": False,
         "active": False, "comments": None, "componentInput": "{\"blocks\":4}"},
    ],
    "batches": [
        {"id": 11, "uuid": "b1", "title": "Default", "active": True, "maxActiveMembers": None,
         "maxTotalMembers": None, "maxTotalWorkers": 50,
         "allowedWorkerTypes": ["PersonalSingle", "GeneralMultiple"], "comments": None,
         "batchInput": "{\"cond\":\"a\"}"},
        {"id": 12, "uuid": "b2", "title": "Pilot", "active": False, "maxActiveMembers": 2,
         "maxTotalMembers": 4, "maxTotalWorkers": None, "allowedWorkerTypes": ["MT"],
         "comments": "x", "batchInput": None},
    ],
}


class _Resp:
    def __init__(self, body, status=200):
        self._body, self.status_code = body, status
        self.text = json.dumps(body)

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(f"HTTP {self.status_code}", request=None, response=self)


@pytest.fixture
def server(monkeypatch):
    log = []
    state = {"study": dict(STUDY)}

    def get(url, params=None, headers=None, **k):
        log.append(("GET", url, dict(params or {})))
        path = url[len(BASE):]
        if path == "/jatos/api/v1/studies/properties":
            s = state["study"]
            return _Resp({"apiVersion": "1.1.0", "data": [{"id": s["id"], "uuid": s["uuid"],
                                                          "title": s["title"]}]})
        if path in [f"/jatos/api/v1/studies/{ref}/properties" for ref in (STUDY["id"], UUID)]:
            if "reply" in state:
                if isinstance(state["reply"], Exception):
                    raise state["reply"]
                return state["reply"]
            s = dict(state["study"])
            if (params or {}).get("withComponentProperties") != "true":
                s["components"] = [{"id": c["id"], "uuid": c["uuid"]} for c in s["components"]]
            if (params or {}).get("withBatchProperties") != "true":
                s["batches"] = [{"id": b["id"], "uuid": b["uuid"]} for b in s["batches"]]
            return _Resp({"apiVersion": "1.1.0", "data": s})
        return _Resp({"error": "unrouted"}, 404)

    def other(method):
        def f(url, *a, **k):
            log.append((method, url, {}))
            raise AssertionError(f"unexpected {method} {url}")
        return f

    monkeypatch.setattr(httpx, "get", get)
    for m in ("post", "patch", "put", "delete"):
        monkeypatch.setattr(httpx, m, other(m.upper()))
    return {"log": log, "state": state}


def test_full_properties_are_returned(server):
    r = srv.get_jatos_study_properties(BASE, TOKEN, UUID)
    assert r["ok"] is True, r
    st = r["study"]
    assert st["endRedirectUrl"] == "https://example.org/done" and st["linearStudy"] is True
    assert st["groupSessionWriteScope"] == "ALL"  # seen on cortex (JATOS 3.11), not in the API schema
    assert st["study_input"] == {"raw": "{\"n\":3}", "value": {"n": 3}}
    assert [c["htmlFilePath"] for c in r["components"]] == ["intro.html", "task/index.html"]
    assert r["components"][1]["active"] is False and r["components"][0]["reloadable"] is True
    assert r["components"][1]["component_input"]["value"] == {"blocks": 4}
    assert r["batches"][0]["maxTotalWorkers"] == 50 and r["batches"][0]["is_default"] is True
    assert r["batches"][1]["maxTotalMembers"] == 4 and r["batches"][1]["is_default"] is False
    assert r["batches"][0]["batch_input"]["value"] == {"cond": "a"}
    assert r["study_id"] == 42 and r["study_uuid"] == UUID and r["jatos_gui_url"]


def test_reading_sends_only_get_and_no_study_code(server):
    r = srv.get_jatos_study_properties(BASE, TOKEN, "42")
    assert r["ok"] is True
    assert all(m == "GET" for m, _, _ in server["log"])
    assert not any("studyCodes" in u for _, u, _ in server["log"])
    assert r["run_url"] is None and "get_jatos_study_url" in r["run_url_error"]


# ── one study, one request (openspec: read-one-study-only; ported from the fork's PR #5) ──

@pytest.mark.parametrize("ref", [UUID, "42", 42, f"  {UUID} "])
def test_one_get_that_names_the_study(server, ref):
    assert srv.get_jatos_study_properties(BASE, TOKEN, ref)["ok"] is True
    assert server["log"] == [("GET", f"{BASE}/jatos/api/v1/studies/{str(ref).strip()}/properties",
                              {"withComponentProperties": "true", "withBatchProperties": "true"})]


@pytest.mark.parametrize("ref", ["", "   ", "..", "7/../8", "7?x=1", "a b"])
def test_an_unusable_reference_is_refused_without_a_request(server, ref):
    r = srv.get_jatos_study_properties(BASE, TOKEN, ref)
    assert r["ok"] is False and "study_uuid_or_id" in r["error"]
    assert server["log"] == []


def test_nothing_is_missing_from_a_full_response(server):
    assert srv.get_jatos_study_properties(BASE, TOKEN, UUID)["missing_fields"] == []


def test_a_field_the_server_did_not_send_is_named_and_null_is_not(server):
    s = server["state"]["study"]
    del s["endRedirectUrl"], s["studyInput"]
    s["components"] = [{k: v for k, v in STUDY["components"][0].items() if k != "reloadable"}]
    s["batches"] = [STUDY["batches"][0],
                    {k: v for k, v in STUDY["batches"][1].items() if k not in ("batchInput", "allowedWorkerTypes")}]
    assert s["studyEntryMsg"] is None and s["batches"][1]["maxTotalWorkers"] is None
    r = srv.get_jatos_study_properties(BASE, TOKEN, UUID)
    assert r["ok"] is True
    assert sorted(r["missing_fields"]) == sorted([
        "study.endRedirectUrl", "study.studyInput", "components[0].reloadable",
        "batches[1].batchInput", "batches[1].allowedWorkerTypes"])


@pytest.mark.parametrize("body", [{"data": []}, {"data": {"id": 42, "uuid": UUID}}, [], {"data": None}])
def test_an_unexpected_shape_is_an_error_not_an_empty_answer(server, body):
    server["state"]["reply"] = _Resp(body)
    r = srv.get_jatos_study_properties(BASE, TOKEN, UUID)
    assert r["ok"] is False and r["error"] and "batches" not in r


def test_a_connection_failure_is_reported_not_raised(server):
    server["state"]["reply"] = httpx.ConnectError("refused")
    r = srv.get_jatos_study_properties(BASE, TOKEN, UUID)
    assert r["ok"] is False and "refused" in r["error"]


def test_a_missing_credential_sends_no_request(server, monkeypatch):
    monkeypatch.delenv("JATOS_TOKEN", raising=False)
    monkeypatch.delenv("JATOS_CREDENTIALS_FILE", raising=False)
    r = srv.get_jatos_study_properties(BASE, study_uuid_or_id=UUID)
    assert r["ok"] is False and r["error"] and server["log"] == []


def test_members_are_a_count_without_user_names(server):
    r = srv.get_jatos_study_properties(BASE, TOKEN, UUID)
    assert r["member_count"] == 2
    assert "example.org" not in json.dumps({k: v for k, v in r.items() if k != "study"}["members"]
                                           if "members" in r else r).replace("https://example.org/done", "")


def test_token_never_in_output(server):
    r = srv.get_jatos_study_properties(BASE, TOKEN, UUID)
    assert TOKEN not in json.dumps(r)


def test_unknown_study_and_missing_argument(server):
    assert srv.get_jatos_study_properties(BASE, TOKEN, "nope")["ok"] is False
    r = srv.get_jatos_study_properties(BASE, TOKEN, "")
    assert r["ok"] is False and "study_uuid_or_id" in r["error"]


def test_old_alias_and_bad_input_do_not_fail(server):
    s = server["state"]["study"]
    s.pop("studyInput")
    s["jsonData"] = "{\"n\":5}"
    s["components"] = [dict(STUDY["components"][0], componentInput="{oops")]
    r = srv.get_jatos_study_properties(BASE, TOKEN, UUID)
    assert r["ok"] is True
    assert r["study"]["study_input"]["value"] == {"n": 5}
    assert r["missing_fields"] == []  # the alias counts as sent
    ci = r["components"][0]["component_input"]
    assert ci["raw"] == "{oops" and ci["value"] is None and "not valid JSON" in ci["error"]


def test_batch_discovery_keeps_fields_and_adds_properties(server):
    r = srv.list_jatos_batches(BASE, TOKEN, UUID)
    assert r["ok"] is True
    b = r["batches"][1]
    for key in ("batch_id", "title", "active", "is_default", "active_worker_types", "active_worker_labels"):
        assert key in b
    assert b["active_worker_labels"] == ["MTurk"]
    assert b["uuid"] == "b2" and b["maxActiveMembers"] == 2 and b["comments"] == "x"
    assert r["batches"][0]["batch_input"]["value"] == {"cond": "a"}


def test_cli_properties_command(server, capsys):
    code = cli.main(["properties", "--url", BASE, "--token", TOKEN, UUID])
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["study"]["title"] == "Flanker"
    assert TOKEN not in json.dumps(out)


def test_normalize_rejects_non_object():
    with pytest.raises(ValueError):
        props.normalize_study_properties([])


@pytest.mark.parametrize("raw,value", [(None, None), ("", None), ({"a": 1}, {"a": 1}), ("[1,2]", [1, 2])])
def test_parse_input(raw, value):
    assert props.parse_input(raw)["value"] == value
