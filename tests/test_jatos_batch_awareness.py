"""batch 是受試連結與結果的歸屬單位（openspec: batch-aware-study-links）。

對應 openspec/specs/mcp-interface：
  - Requirement: Participant run_url is a study-code link（batch 歸屬與一致性）
  - Requirement: Batches and their active worker types are discoverable
  - Requirement: JATOS REST v1.0.1 quirks honored（不可建立 ≠ 不可讀取）

端點與模型權威來源：JATOS v3.9.4（`info.version: 1.0.1`＝本專案 pinned 目標）。

`modules/gui/conf/gui.routes`：
    getStudyCodes(id, batchId: Option[java.lang.Long], type, comment ?= null, amount ?= 1)
    getStudyProperties(id, withComponentProperties ?= false, withBatchProperties ?= false)

`StudyLinkService.getStudyCodes`：`batchId.nonEmpty()` 取該 batch，否則
`study.getDefaultBatch()`；而 `Study.getDefaultBatch()` 即 `batchList.get(0)`
（`@OrderColumn(name = "batchList_order")`，順序即 API 回應順序）。

⚠️ **`getGeneralRun` 不檢查 `allowedWorkerTypes`**：對一個已停用 General Multiple 的
batch 索取該型態的碼，JATOS 照樣建立並回傳一個 study code。那條連結在受試端才會被
Publix 拒絕。所以「該型態是否啟用」**只能由我們自己讀 batch properties 判斷**，
不能指望端點報錯——這是本檔多數測試存在的理由。

`Batch.allowedWorkerTypes` 是 `Set<String>`，存的是 `WORKER_TYPE` 常數，
其中 MTurk 的常數是 **"MT"** 而非 UI 顯示的 "MTurk"。
"""
import httpx
import pytest

from jatos_mcp import server as srv

BASE = "http://127.0.0.1:9000"
STUDY_UUID = "12345678-1234-1234-1234-123456789abc"
CODE_DEFAULT = "DEFAULTCODE"
CODE_TEST = "TESTBATCHCODE"
CODE_WAVE2 = "WAVE2CODE"

# 現場實例（study「圖文符合度調查」）：兩個 batch，General Multiple 一開一關。
BATCH_DEFAULT = {
    "id": 118,
    "title": "Default",
    "active": True,
    "allowedWorkerTypes": ["PersonalSingle", "PersonalMultiple", "GeneralMultiple"],
}
BATCH_TEST = {
    "id": 144,
    "title": "TEST",
    "active": True,
    "allowedWorkerTypes": ["PersonalSingle", "PersonalMultiple"],  # ← 無 GeneralMultiple
}
# 非預設、但有啟用 GeneralMultiple：用來驗證 batchId 確實送出去了。
# 拿預設 batch 驗不了——省略 batchId 時 JATOS 本來就落到它，兩種行為無從區分。
BATCH_WAVE2 = {
    "id": 200,
    "title": "Wave 2",
    "active": True,
    "allowedWorkerTypes": ["GeneralMultiple"],
}


class _FakeResp:
    def __init__(self, body, status=200):
        self._body = body
        self.status_code = status

    def raise_for_status(self):
        pass

    def json(self):
        return self._body


def _install(monkeypatch, *, get_log=None, post_log=None, batches=None,
             mutation_log=None):
    """GET 分流：studyCodes／studies/{id}/properties（batch）／studies/properties（清單）。"""
    batch_list = batches if batches is not None else [BATCH_DEFAULT, BATCH_TEST, BATCH_WAVE2]
    study_row = {"id": 7, "uuid": STUDY_UUID, "title": "圖文符合度調查"}

    def fake_get(url, **k):
        params = k.get("params")
        if get_log is not None:
            get_log.append((url, params))
        if "studyCodes" in url:
            # batchId 決定拿到哪一批的碼；省略則落到預設 batch（batchList[0]）
            bid = str((params or {}).get("batchId", "")) or str(batch_list[0]["id"])
            code = {str(BATCH_TEST["id"]): CODE_TEST,
                    str(BATCH_WAVE2["id"]): CODE_WAVE2}.get(bid, CODE_DEFAULT)
            return _FakeResp({"data": [code]}, 200)
        if url.endswith("/properties") and "/studies/7/" in url:
            # 真機回應的鍵名是 "batches"（非 Java 端欄位名 batchList）——
            # 2026-09-03 對 local JATOS study 82 實測確認
            return _FakeResp({"apiVersion": "1.0.1",
                              "data": dict(study_row, batches=batch_list)}, 200)
        return _FakeResp({"data": [study_row]}, 200)

    def fake_post(url, **k):
        if post_log is not None:
            post_log.append((url, k.get("params")))
        if "results/metadata" in url:
            return _FakeResp({"data": [{"studyResults": [
                {"id": 1, "workerId": 11, "studyState": "FINISHED"}]}]}, 200)
        return _FakeResp({}, 200)

    def _mutate(name):
        def _f(url, **k):
            if mutation_log is not None:
                mutation_log.append((name, url))
            return _FakeResp({}, 200)
        return _f

    monkeypatch.setattr(httpx, "get", fake_get)
    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr(httpx, "put", _mutate("put"), raising=False)
    monkeypatch.setattr(httpx, "delete", _mutate("delete"))


# 真機回應的原樣切片（local JATOS study 82，2026-09-03）：確認鍵名與欄位齊全。
# 由 Java 模型的欄位名（`Study.batchList`）推 JSON 鍵名會推錯——實際是 "batches"。
REAL_PROPERTIES_BODY = {
    "apiVersion": "1.0.1",
    "data": {
        "id": 82, "uuid": "5d6cd078-039b-9757-a2af-e6a6374013af",
        "title": "cb_sequential_4arm", "active": True,
        "components": [{"id": 98, "uuid": "72494435-c0c9-4986-b12f-92cfc5117d0a"}],
        "batches": [{
            "id": 82, "uuid": "4bc1cb3c-b087-4e82-ac5e-498c9719f800",
            "title": "Default", "active": True,
            "maxActiveMembers": None, "maxTotalMembers": None, "maxTotalWorkers": None,
            "comments": None, "batchInput": None,
            "allowedWorkerTypes": ["PersonalSingle", "GeneralMultiple", "PersonalMultiple"],
        }],
        "members": [{"id": 1, "username": "admin"}],
    },
}


def test_real_properties_body_is_parsed(monkeypatch):
    """對真機回應形狀的迴歸：鍵名為 "batches"，且 data 包在 apiVersion 之下。"""
    from jatos_mcp.server import _jatos_batch_list

    monkeypatch.setattr(httpx, "get", lambda url, **k: _FakeResp(REAL_PROPERTIES_BODY, 200))
    batches, err = _jatos_batch_list(BASE, "tok", 82)

    assert err is None, err
    assert len(batches) == 1, batches
    b = batches[0]
    assert b["batch_id"] == 82 and b["title"] == "Default" and b["is_default"] is True
    assert "GeneralMultiple" in b["active_worker_types"]
    assert "General Multiple" in b["active_worker_labels"]
    assert "GeneralSingle" not in b["active_worker_types"]


def _code_calls(log):
    return [(u, p) for u, p in log if "studyCodes" in u]


# ── 4.1 batch_id 一路帶到取碼 ──────────────────────────────────

def test_batch_id_flows_into_study_code_request(monkeypatch):
    """帶 batch_id 的結果查詢，取碼請求 SHALL 帶同一個 batchId。

    用非預設的 Wave 2（200）而非 TEST（144）：144 停用了 GeneralMultiple，
    取碼在送出前就會被擋下，驗不到傳遞；而預設 batch 省略 batchId 時本來就是它。
    """
    log = []
    _install(monkeypatch, get_log=log)

    res = srv.list_jatos_results(BASE, "tok", STUDY_UUID, batch_id=str(BATCH_WAVE2["id"]), with_run_url=True)

    hits = _code_calls(log)
    assert hits, f"未向 studyCodes 端點索取：{log}"
    _, params = hits[-1]
    assert str((params or {}).get("batchId")) == str(BATCH_WAVE2["id"]), params
    assert res["run_url"] == f"{BASE}/publix/{CODE_WAVE2}", res["run_url"]


def test_batch_filtered_response_carries_that_batchs_link(monkeypatch):
    """資料是 TEST batch 的，連結就不得是 Default batch 的。"""
    _install(monkeypatch)

    res = srv.list_jatos_results(BASE, "tok", STUDY_UUID, batch_id=str(BATCH_TEST["id"]), with_run_url=True)

    assert res["run_url"] != f"{BASE}/publix/{CODE_DEFAULT}", (
        "回應描述 TEST batch，卻附上 Default batch 的連結——"
        "資料與連結指向不同母體，且 payload 裡看不出來"
    )


# ── 4.3 停用的 worker type ────────────────────────────────────

def test_deactivated_worker_type_yields_named_reason(monkeypatch):
    """TEST batch 未啟用 GeneralMultiple → run_url 為 None，且說出是哪個 batch、哪個型態。

    JATOS 端不會擋（`getGeneralRun` 不看 `allowedWorkerTypes`，照樣回一個碼），
    所以這個判斷必須由我們讀 batch properties 自行完成。
    """
    _install(monkeypatch)

    res = srv.list_jatos_results(BASE, "tok", STUDY_UUID, batch_id=str(BATCH_TEST["id"]), with_run_url=True)

    assert res["run_url"] is None, res["run_url"]
    assert res.get("study_code") is None
    reason = str(res.get("run_url_error") or "")
    assert str(BATCH_TEST["id"]) in reason, reason
    assert "GeneralMultiple" in reason or "General Multiple" in reason, reason


def test_active_worker_type_still_yields_a_link(monkeypatch):
    """Default batch 有啟用 GeneralMultiple → 照常給連結，且無錯誤說明。"""
    _install(monkeypatch)

    res = srv.list_jatos_results(BASE, "tok", STUDY_UUID,
                                 batch_id=str(BATCH_DEFAULT["id"]), with_run_url=True)

    assert res["run_url"] == f"{BASE}/publix/{CODE_DEFAULT}", res["run_url"]
    assert res.get("run_url_error") in (None, "")


# ── 4.4 新工具：列 batch 與啟用中的 worker type ───────────────

def test_list_batches_reports_active_worker_types(monkeypatch):
    _install(monkeypatch)

    res = srv.list_jatos_batches(BASE, "tok", STUDY_UUID)

    assert res["ok"] is True, res
    batches = {b["batch_id"]: b for b in res["batches"]}
    assert set(batches) == {118, 144, 200}, batches
    assert batches[118]["title"] == "Default"
    assert "GeneralMultiple" in batches[118]["active_worker_types"]
    assert "GeneralMultiple" not in batches[144]["active_worker_types"]


def test_list_batches_marks_the_default_batch(monkeypatch):
    """預設 batch＝batchList[0]（Study.getDefaultBatch）——省略 batchId 時的落點。"""
    _install(monkeypatch)

    res = srv.list_jatos_batches(BASE, "tok", STUDY_UUID)

    defaults = [b["batch_id"] for b in res["batches"] if b.get("is_default")]
    assert defaults == [118], res["batches"]


def test_list_batches_requests_batch_properties(monkeypatch):
    """SHALL 帶 withBatchProperties=true——batch 不可建立，不代表不可讀取。"""
    log = []
    _install(monkeypatch, get_log=log)

    srv.list_jatos_batches(BASE, "tok", STUDY_UUID)

    hits = [(u, p) for u, p in log if u.endswith("/properties") and "/studies/7/" in u]
    assert hits, f"未請求 study 層 properties：{log}"
    _, params = hits[-1]
    assert str((params or {}).get("withBatchProperties")).lower() in ("true", "1"), params


def test_list_batches_never_mutates(monkeypatch):
    mutations = []
    _install(monkeypatch, mutation_log=mutations)

    srv.list_jatos_batches(BASE, "tok", STUDY_UUID)

    assert mutations == [], mutations


def test_list_batches_does_not_request_a_study_code(monkeypatch):
    """取碼不是唯讀動作——`getGeneralRun` 在無既存 StudyLink 時會建立一筆。

    只發 GET 不等於沒有副作用；發現工具不該在伺服器上留下資料列。
    （2026-09-03 對 local JATOS study 118 驗收時發現本工具原本會取碼。）
    """
    log = []
    _install(monkeypatch, get_log=log)

    res = srv.list_jatos_batches(BASE, "tok", STUDY_UUID)

    assert _code_calls(log) == [], _code_calls(log)
    assert res["ok"] is True
    assert res["run_url"] is None


def test_list_batches_unresolvable_study_fails_closed(monkeypatch):
    _install(monkeypatch)

    res = srv.list_jatos_batches(BASE, "tok", "no-such-uuid")

    assert res["ok"] is False
    assert res["study_id"] is None
    assert "error" in res


def test_mturk_active_type_uses_the_MT_constant(monkeypatch):
    """`allowedWorkerTypes` 存的是 WORKER_TYPE 常數；MTurk 的常數是 "MT"。

    以 UI 標籤 "MTurk" 做集合比對會漏判，故一併報出人類可讀的標籤。
    """
    _install(monkeypatch, batches=[dict(BATCH_DEFAULT, allowedWorkerTypes=["MT"])])

    res = srv.list_jatos_batches(BASE, "tok", STUDY_UUID)

    b = res["batches"][0]
    assert "MT" in b["active_worker_types"]
    assert "MTurk" in b.get("active_worker_labels", []), b


# ── 4.5 未指定 batch 的既有路徑不得改變 ───────────────────────

def test_default_path_sends_no_batch_id(monkeypatch):
    """回歸：不指定 batch 時，請求形狀與本 change 之前逐字相同。"""
    log = []
    _install(monkeypatch, get_log=log)

    res = srv.list_jatos_results(BASE, "tok", STUDY_UUID, with_run_url=True)

    _, params = _code_calls(log)[-1]
    assert "batchId" not in (params or {}), params
    assert (params or {}).get("type") == "GeneralMultiple", params
    assert res["run_url"] == f"{BASE}/publix/{CODE_DEFAULT}"


def test_get_study_url_default_path_unchanged(monkeypatch):
    log = []
    _install(monkeypatch, get_log=log)

    res = srv.get_jatos_study_url(BASE, "tok", STUDY_UUID)

    assert res["run_url"] == f"{BASE}/publix/{CODE_DEFAULT}"
    _, params = _code_calls(log)[-1]
    assert "batchId" not in (params or {}), params


def test_batch_properties_unreadable_does_not_block_the_link(monkeypatch):
    """讀不到 batch properties 是便利性損失，不是連結的否決權。"""
    def fake_get(url, **k):
        if "studyCodes" in url:
            return _FakeResp({"data": [CODE_DEFAULT]}, 200)
        if url.endswith("/properties") and "/studies/7/" in url:
            raise httpx.ConnectError("batch properties unavailable")
        return _FakeResp({"data": [{"id": 7, "uuid": STUDY_UUID, "title": "t"}]}, 200)

    monkeypatch.setattr(httpx, "get", fake_get)
    monkeypatch.setattr(httpx, "post", lambda url, **k: _FakeResp(
        {"data": [{"studyResults": []}]}, 200))

    res = srv.list_jatos_results(BASE, "tok", STUDY_UUID, with_run_url=True)

    assert res["run_url"] == f"{BASE}/publix/{CODE_DEFAULT}"


# ── 讀結果的工具預設不取碼（2026-12-15 本機驗證的發現）────────

def test_list_results_requests_no_study_code_by_default(monkeypatch):
    """取碼會在伺服器建立 StudyLink；讀結果不該有這個副作用。"""
    log = []
    _install(monkeypatch, get_log=log)

    res = srv.list_jatos_results(BASE, "tok", STUDY_UUID, batch_id=str(BATCH_WAVE2["id"]))

    assert _code_calls(log) == [], _code_calls(log)
    assert res["ok"] is True
    assert res["run_url"] is None
    assert "get_jatos_study_url" in str(res["run_url_error"])
