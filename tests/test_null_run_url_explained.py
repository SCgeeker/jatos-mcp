"""刻意不取碼造成的 null run_url 要說出原因。

對應規範 mcp-interface：Reading does not request a study code, and a deliberate null says so

`run_url_error` 存在的唯一理由，是讓 null 的 `run_url` 分得出原因：連線失敗、token 失效、
study 不存在、該 batch 未啟用此 worker type。`list_jatos_batches` 加進第五種——**功能完全
正常，只是它依設計不取碼**（取碼會在伺服器建立一筆 StudyLink，發現工具不該留下資料列）。

讓那個欄位跟著 null，等於把唯一能行動的那一種，弄得跟四種不能行動的一模一樣，
而且發生在「無從分辨的 null 是缺陷」正是其存在理由的那個工具上。

現場回報：peer 看到 null，又看到同一輪對話裡另外兩個工具對同一個 study 都拿得到
run_url，於是推測 batch-aware 那次改動弄壞了取碼路徑。猜錯了，但**會這樣猜正是因為
回應沒給任何線索**。
"""
import httpx
import pytest

from jatos_mcp import server as srv

BASE = "http://127.0.0.1:9000"
UUID = "3c7b1e42-9d55-4a10-8f63-1b0e77c4a2d9"


class _Resp:
    def __init__(self, body, status=200):
        self._body = body
        self.status_code = status

    def raise_for_status(self):
        pass

    def json(self):
        return self._body


def _install(monkeypatch, *, gm_active=True, codes_fail=False, get_log=None):
    types = ["PersonalSingle", "PersonalMultiple"] + (["GeneralMultiple"] if gm_active else [])

    def fake_get(url, **k):
        if get_log is not None:
            get_log.append(url)
        if "studyCodes" in url:
            if codes_fail:
                raise httpx.ConnectError("studyCodes unavailable")
            return _Resp({"data": ["CODE"]})
        if url.endswith("/properties") and "/studies/118/" in url:
            return _Resp({"data": {"id": 118, "uuid": UUID, "batches": [
                {"id": 118, "title": "Default", "active": True,
                 "allowedWorkerTypes": types}]}})
        return _Resp({"data": [{"id": 118, "uuid": UUID, "title": "圖文符合度調查"}]})

    monkeypatch.setattr(httpx, "get", fake_get)


def test_discovery_explains_its_null_link(monkeypatch):
    log = []
    _install(monkeypatch, get_log=log)

    res = srv.list_jatos_batches(BASE, "tok", "118")

    assert res["ok"] is True
    assert res["run_url"] is None
    msg = str(res.get("run_url_error") or "")
    assert msg, "刻意不取碼時 run_url_error 不得為 None"
    assert "get_jatos_study_url" in msg, msg
    # 說明文字不得靠額外請求產生
    assert not [u for u in log if "studyCodes" in u], log


def test_deliberate_message_is_distinguishable_from_failure(monkeypatch):
    """刻意不取 vs 取不到，兩種訊息必須分得開。"""
    _install(monkeypatch)
    deliberate = str(srv.list_jatos_batches(BASE, "tok", "118").get("run_url_error") or "")

    _install(monkeypatch, codes_fail=True)
    failed = str(srv.list_jatos_results(BASE, "tok", "118", with_run_url=True).get("run_url_error") or "")

    assert deliberate and failed
    assert deliberate != failed, deliberate


def test_code_failure_message_unchanged(monkeypatch):
    """回歸：取不到 code 的既有訊息不得被刻意不取的文字取代。"""
    _install(monkeypatch, codes_fail=True)

    res = srv.list_jatos_results(BASE, "tok", "118", with_run_url=True)

    assert res["run_url"] is None
    msg = str(res.get("run_url_error") or "")
    assert "取不到" in msg, msg
    assert "get_jatos_study_url" not in msg, msg


def test_deactivated_worker_type_message_unchanged(monkeypatch):
    """回歸：型態停用的既有訊息仍點名 batch 與型態。"""
    _install(monkeypatch, gm_active=False)

    res = srv.list_jatos_results(BASE, "tok", "118", batch_id="118", with_run_url=True)

    assert res["run_url"] is None
    msg = str(res.get("run_url_error") or "")
    assert "118" in msg and "GeneralMultiple" in msg, msg
