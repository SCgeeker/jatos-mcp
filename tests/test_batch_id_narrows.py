"""`batch_id` 必須縮小結果集，且永不跨 study。

對應規範 mcp-interface：Result selectors are sent singly and checked by the tool

JATOS 的 result selector 是**聯集後去重**，不是交集。實測 local：

    studyUuid=5                → 5 筆  ids=[13,14,15,16,17]
    batchId=14 only            → 1 筆  ids=[41]
    studyUuid=5 + batchId=14   → 6 筆  ids=[13,14,15,16,17,41]   ← 相加
    studyUuid=5 + batchId=5    → 5 筆                            ← 去重，batch_id 無效果
    studyUuid=118 + batchId=82 → 9 筆全是 study 82 的資料

所以「同時送 studyUuid 與 batchId」永遠不會縮小：batch 在該 study 裡 → 聯集就是整個
study；batch 在別的 study → 那個 study 的資料被安靜混進來。唯一能取得「就這一批」的
形狀是**只送 batchId**。

而打錯一個數字不會失敗——它會成功並回傳別人研究的資料，那些列格式完好、id 合理，
寫進 CSV 之後與請求的那批再也分不出來。所以本層必須自己驗 batch 歸屬，API 不驗。

⚠️ 這個 bug 之所以躲過 13 個既有測試，是因為那些 fake 是照「batch_id 會過濾」的假設
寫的：fake 依 batchId 回傳對應資料，於是假設錯了 fixture 跟著錯，全綠。
本檔的 fake 因此**不模擬過濾**——它只忠實記錄送出的參數。
"""
import io
import json
import zipfile

import httpx
import pytest

from jatos_mcp import server as srv

BASE = "http://127.0.0.1:9000"
UUID = "3c7b1e42-9d55-4a10-8f63-1b0e77c4a2d9"
STUDY_ID = 118
OWN_BATCH = 118      # 本 study 的 Default
OWN_BATCH_2 = 144    # 本 study 的 TEST
FOREIGN_BATCH = 82   # 屬於另一個 study


class _Resp:
    def __init__(self, body=None, content=b"", status=200):
        self._body = body
        self.content = content
        self.status_code = status

    def raise_for_status(self):
        pass

    def json(self):
        return self._body


def _empty_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("metadata.json", json.dumps({"data": [{"studyResults": []}]}))
    return buf.getvalue()


def _install(monkeypatch, *, batches=(OWN_BATCH, OWN_BATCH_2), batch_list_fails=False):
    """只記錄請求，**不模擬過濾**——fake 不該內建被測行為的假設。"""
    gets, posts = [], []

    def fake_get(url, **k):
        params = k.get("params")
        gets.append((url, dict(params or {})))
        if url.endswith("/properties") and f"/studies/{STUDY_ID}/" in url:
            if batch_list_fails:
                raise httpx.ConnectError("batch properties unavailable")
            return _Resp({"data": {"id": STUDY_ID, "uuid": UUID, "batches": [
                {"id": b, "title": f"b{b}", "active": True,
                 "allowedWorkerTypes": ["GeneralMultiple"]} for b in batches]}})
        if "studyCodes" in url:
            return _Resp({"data": ["CODE"]})
        if "results/metadata" in url:
            return _Resp({"data": [{"studyResults": []}]})
        return _Resp({"data": [{"id": STUDY_ID, "uuid": UUID, "title": "圖文符合度調查"}]})

    def fake_post(url, **k):
        posts.append((url, dict(k.get("params") or {})))
        if "results/metadata" in url:
            return _Resp({"data": [{"studyResults": []}]})
        return _Resp(content=_empty_zip())

    monkeypatch.setattr(httpx, "get", fake_get)
    monkeypatch.setattr(httpx, "post", fake_post)
    return gets, posts


def _result_calls(gets, posts):
    """所有打到 results 端點的請求（GET 或 POST 都算）。"""
    return [(u, p) for u, p in (gets + posts) if "/api/v1/results" in u]


# ── 只送 batchId ──────────────────────────────────────────────

def test_batch_id_is_the_only_selector(monkeypatch, tmp_path):
    gets, posts = _install(monkeypatch)

    srv.export_jatos_results(BASE, "tok", str(STUDY_ID), str(tmp_path / "o.csv"),
                             batch_id=str(OWN_BATCH_2))

    calls = _result_calls(gets, posts)
    assert calls, "未發出結果請求"
    _u, params = calls[-1]
    assert str(params.get("batchId")) == str(OWN_BATCH_2), params
    assert "studyUuid" not in params, (
        "同時送 studyUuid 與 batchId 會被 JATOS 做聯集——結果只會變大不會變小：" + str(params))


def test_list_results_uses_the_same_shape(monkeypatch):
    gets, posts = _install(monkeypatch)

    srv.list_jatos_results(BASE, "tok", str(STUDY_ID), batch_id=str(OWN_BATCH_2))

    _u, params = _result_calls(gets, posts)[-1]
    assert str(params.get("batchId")) == str(OWN_BATCH_2)
    assert "studyUuid" not in params, params


def test_without_batch_id_selector_is_study_uuid(monkeypatch, tmp_path):
    """回歸：不帶 batch_id 的路徑逐字不變。"""
    gets, posts = _install(monkeypatch)

    srv.export_jatos_results(BASE, "tok", str(STUDY_ID), str(tmp_path / "o.csv"))

    _u, params = _result_calls(gets, posts)[-1]
    assert params.get("studyUuid") == UUID, params
    assert "batchId" not in params, params


# ── 跨 study 必須拒絕，且零請求 ───────────────────────────────

def test_foreign_batch_is_refused_with_zero_requests(monkeypatch, tmp_path):
    """打錯一個數字不該成功並回傳別人研究的資料。"""
    gets, posts = _install(monkeypatch)

    res = srv.export_jatos_results(BASE, "tok", str(STUDY_ID), str(tmp_path / "o.csv"),
                                   batch_id=str(FOREIGN_BATCH))

    assert res.get("ok") is False, res
    text = str(res.get("error", ""))
    assert str(FOREIGN_BATCH) in text and str(STUDY_ID) in text, text
    assert _result_calls(gets, posts) == [], "拒絕時不得發出結果請求"


def test_empty_own_batch_succeeds_and_is_distinguishable(monkeypatch, tmp_path):
    """本 study 的空 batch → ok:true、0 列；必須與「打錯 id」分得開。"""
    _install(monkeypatch)

    res = srv.export_jatos_results(BASE, "tok", str(STUDY_ID), str(tmp_path / "o.csv"),
                                   batch_id=str(OWN_BATCH_2))

    assert res["ok"] is True, res
    assert res["row_count"] == 0


# ── batch 清單讀不到 ─────────────────────────────────────────

def test_unreadable_batch_list_refuses_when_batch_id_given(monkeypatch, tmp_path):
    """與取碼路徑相反：那裡讀不到只是少一條便利連結，這裡是可能交出別人的資料。"""
    gets, posts = _install(monkeypatch, batch_list_fails=True)

    res = srv.export_jatos_results(BASE, "tok", str(STUDY_ID), str(tmp_path / "o.csv"),
                                   batch_id=str(OWN_BATCH_2))

    assert res.get("ok") is False, res
    assert _result_calls(gets, posts) == [], "未驗證就不得發出結果請求"


def test_unreadable_batch_list_does_not_block_the_plain_path(monkeypatch, tmp_path):
    """不帶 batch_id 時，batch 清單讀不到不該擋掉正常匯出。"""
    _install(monkeypatch, batch_list_fails=True)

    res = srv.export_jatos_results(BASE, "tok", str(STUDY_ID), str(tmp_path / "o.csv"))

    assert res["ok"] is True, res
