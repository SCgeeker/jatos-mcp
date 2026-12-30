"""harden-jatos-client §4 — JATOS client 三個回應／輸入處理缺陷的驗收測試。

對應規範：openspec/changes/harden-jatos-client/specs/jatos-pipeline/spec.md
- MODIFIED「import URL is the JATOS root only」：正規化由工具負責，非呼叫端
- ADDED「JATOS error responses carry the server's own error body」
- ADDED「Import returns the identity of the study it created」

三者的共同失效模式是**症狀與原因無關**：尾斜線的症狀是 404（與 token 失效無從分辨）、
匯入失敗的症狀是裸 500（真正的 IO_ERROR 只在 body 裡）、匯入成功的症狀是空的
run_url（讀起來像失敗，而最自然的補救——再匯一次——正是最糟的動作）。
"""
import httpx
import pytest

from jatos_mcp import server as srv

STUDY_UUID = "12345678-1234-1234-1234-123456789abc"  # 見 conftest.MINIMAL_SCRIPT


class _FakeResp:
    def __init__(self, body, status=200, text=""):
        self._body = body
        self.status_code = status
        self.text = text or str(body)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                f"Server error '{self.status_code}'", request=None, response=self)

    def json(self):
        return self._body


@pytest.fixture(autouse=True)
def _allow_deploy(monkeypatch):
    """本檔案測的是閘**之後**的請求處理，一律先通過部署能力閘。"""
    monkeypatch.setenv("JATOS_ALLOW_DEPLOY", "1")


# ═══════════════════════════════════════════════════════════════
# 1. URL 正規化（3.1／3.2）
# ═══════════════════════════════════════════════════════════════

@pytest.mark.parametrize("raw", [
    "https://jatos.example.org/",
    "https://jatos.example.org//",
    "https://jatos.example.org/jatos",
    "https://jatos.example.org/jatos/",
])
def test_base_absorbs_trailing_slash_and_jatos_suffix(raw):
    assert srv._jatos_base(raw) == "https://jatos.example.org"


def test_base_leaves_correct_url_untouched():
    """零行為改變：既有正確用法正規化後必須與原本完全相同。"""
    assert srv._jatos_base("https://jatos.example.org") == "https://jatos.example.org"
    assert srv._jatos_base("http://127.0.0.1:9000") == "http://127.0.0.1:9000"


def test_base_does_not_eat_a_path_named_jatos_something():
    """只剝尾端獨立的 /jatos 節段，不得誤傷其他路徑。"""
    assert srv._jatos_base("https://h/jatosfoo") == "https://h/jatosfoo"


@pytest.mark.parametrize("raw", ["http://127.0.0.1:9000/", "http://127.0.0.1:9000/jatos"])
def test_tools_request_the_normalized_path(monkeypatch, raw):
    """尾斜線的實際症狀是 //jatos/... → 404，看起來像 token 失效。"""
    seen = []
    monkeypatch.setattr(httpx, "get", lambda url, **k: seen.append(url) or _FakeResp({"data": []}, 200))
    srv.list_jatos_studies(raw, "tok")
    srv.get_jatos_study_url(raw, "tok", STUDY_UUID)
    assert len(seen) >= 2
    assert all(u.startswith("http://127.0.0.1:9000/jatos/api/") for u in seen), seen


# ═══════════════════════════════════════════════════════════════
# 2. 錯誤 body 帶回（3.3／3.4）
# ═══════════════════════════════════════════════════════════════


# ═══════════════════════════════════════════════════════════════
# 3. 匯入回報 study 身分（3.5）
# ═══════════════════════════════════════════════════════════════


# ═══════════════════════════════════════════════════════════════
# 4. error body 適用**所有** JATOS 工具，不只 import（3.4 補正）
# ═══════════════════════════════════════════════════════════════

def test_status_error_carries_body(monkeypatch):
    """spec 寫的是「any JATOS request」——唯讀工具同樣要帶出 body。"""
    body = '{"code":"TOKEN_INVALID","message":"nope"}'
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _FakeResp({}, 401, text=body))
    res = srv.get_jatos_status("http://localhost:9000", "bad")
    err = str(res.get("error", ""))
    assert "401" in err and "TOKEN_INVALID" in err, err


def test_list_studies_error_carries_body(monkeypatch):
    body = '{"code":"FORBIDDEN"}'
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _FakeResp({}, 403, text=body))
    res = srv.list_jatos_studies("http://localhost:9000", "bad")
    err = str(res[0].get("error", ""))
    assert "403" in err and "FORBIDDEN" in err, err


def test_non_http_exception_is_reported_as_is(monkeypatch):
    """連線失敗／逾時沒有 body 可帶，不得因此吞掉原始訊息。"""
    def boom(*a, **k):
        raise httpx.ConnectError("connection refused")
    monkeypatch.setattr(httpx, "get", boom)
    res = srv.get_jatos_status("http://localhost:9000", "tok")
    assert "connection refused" in str(res.get("error", ""))


def test_long_error_body_is_cut_and_says_so(monkeypatch):
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _FakeResp({}, 500, text="IO_ERROR " + "x" * 5000))
    err = srv.get_jatos_status("http://localhost:9000", "tok")["error"]
    assert "500" in err and "IO_ERROR" in err and "已截斷" in err
    assert len(err) < 1000
