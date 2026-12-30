"""run_url 為 study-code 連結 ＋ 覆蓋部署走複數 DELETE 端點（fix-jatos-redeploy-and-run-url）。

對應 openspec/specs/mcp-interface：
  - Requirement: Participant run_url is a study-code link
  - Requirement: Study deletion uses the plural studies endpoint
  - Requirement: JATOS REST v1.0.1 quirks honored（studyCodes 為 REST 可得）

端點權威來源：JATOS v3.9.4 的 `jatos-api.yaml`（`info.version: 1.0.1`＝本專案 pinned 目標）。
該清單中 `/jatos/api/v1/study` 僅 POST、`/jatos/api/v1/studies/{id}` 僅 GET、
`/jatos/api/v1/studies/{id}/studyCodes` 為 GET——**單數 DELETE 端點不存在於任何版本**。
受試連結格式 `{url}/publix/{studyCode}` 見 JATOS「Run your Study with Study Links」文件。

現場實證（2026-08-05 local JATOS）：舊制 `/publix/{uuid}/start?batchId=1&generalMultiple` 回 400；
`/publix/4RJQJYHH25A` 正常；`DELETE /jatos/api/v1/studies/{id}` 有效、單數版 404。
"""
import httpx
import pytest

from jatos_mcp import server as srv

BASE = "http://127.0.0.1:9000"
STUDY_UUID = "12345678-1234-1234-1234-123456789abc"  # 見 conftest.MINIMAL_SCRIPT
CODE = "4RJQJYHH25A"


class _FakeResp:
    def __init__(self, body, status=200):
        self._body = body
        self.status_code = status

    def raise_for_status(self):
        pass

    def json(self):
        return self._body


@pytest.fixture(autouse=True)
def _allow_deploy(monkeypatch):
    monkeypatch.setenv("JATOS_ALLOW_DEPLOY", "1")


def _install_fakes(monkeypatch, *, codes_body=None, codes_raises=False,
                   properties=None, get_log=None):
    """GET 分流：studyCodes vs studies/properties；POST/DELETE 記錄。"""
    props = {"data": properties if properties is not None else []}

    def fake_get(url, **k):
        if get_log is not None:
            get_log.append((url, k.get("params")))
        if "studyCodes" in url:
            if codes_raises:
                raise httpx.ConnectError("studyCodes unavailable")
            return _FakeResp(codes_body if codes_body is not None else {"data": [CODE]}, 200)
        return _FakeResp(props, 200)

    monkeypatch.setattr(httpx, "get", fake_get)
    return props


# ── run_url：import 路徑 ──────────────────────────────────────


# ── run_url：查詢路徑 ────────────────────────────────────────

def test_get_study_url_returns_study_code_link(monkeypatch):
    _install_fakes(monkeypatch, properties=[{"id": 42, "uuid": STUDY_UUID, "title": "T"}])

    res = srv.get_jatos_study_url(BASE, "tok", STUDY_UUID)

    assert res["ok"] is True and res["study_id"] == 42
    assert res["run_url"] == f"{BASE}/publix/{CODE}"
    assert "batchId=" not in res["run_url"]


def test_resolve_study_returns_study_code_link(monkeypatch):
    """結果匯出工具共用的解析 helper 也不得回傳舊制連結。"""
    _install_fakes(monkeypatch, properties=[{"id": 42, "uuid": STUDY_UUID, "title": "T"}])

    res = srv._jatos_resolve_study(BASE, "tok", "42")

    assert res["ok"] is True
    assert res["run_url"] == f"{BASE}/publix/{CODE}"


STUDY = [{"id": 42, "uuid": STUDY_UUID, "title": "T"}]


def test_study_code_requested_as_general_multiple(monkeypatch):
    log = []
    _install_fakes(monkeypatch, properties=STUDY, get_log=log)
    srv.get_jatos_study_url(BASE, "tok", STUDY_UUID)
    hits = [(u, p) for u, p in log if "studyCodes" in u]
    assert hits, log
    assert hits[-1][0] == f"{BASE}/jatos/api/v1/studies/42/studyCodes"
    assert hits[-1][1]["type"] == "GeneralMultiple"


@pytest.mark.parametrize("body", [{"data": [CODE]}, [CODE], CODE], ids=["openapi", "list", "string"])
def test_study_code_response_shapes_tolerated(monkeypatch, body):
    _install_fakes(monkeypatch, properties=STUDY, codes_body=body)
    assert srv.get_jatos_study_url(BASE, "tok", STUDY_UUID)["run_url"] == f"{BASE}/publix/{CODE}"


@pytest.mark.parametrize("fakes", [{"codes_raises": True}, {"codes_body": {"data": []}}], ids=["error", "empty"])
def test_missing_code_yields_null_link_not_a_broken_one(monkeypatch, fakes):
    """取不到 code 時 run_url 為 None，不得回退成會 400 的舊制連結。"""
    _install_fakes(monkeypatch, properties=STUDY, **fakes)
    res = srv.get_jatos_study_url(BASE, "tok", STUDY_UUID)
    assert res["study_id"] == 42 and res["run_url"] is None, res


# ── 覆蓋部署的 DELETE 端點 ───────────────────────────────────

