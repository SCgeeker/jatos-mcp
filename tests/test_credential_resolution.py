"""憑證不必進入對話（openspec: credentials-need-not-enter-conversation）。

對應 openspec/specs/mcp-interface：
  - Credentials are runtime-supplied and never agent-readable（MODIFIED）
  - A resolved credential never reaches any output
  - Credential resolution failures are distinguishable

每個 JATOS 工具都把 `token` 列為必填參數 ⇒ 要呼叫工具就得把憑證實體化進對話脈絡。
現場事故：有 session 被 host 的 Credential Materialization 保護擋下，整條 MCP 路徑
走不了，改用 `curl` 完成同一件事——而那條路沒有本專案任何防護（未完成 result 解析、
batch 歸屬驗證、覆蓋閘、稽核）。**把工具做得無法在安全設定下使用，等於把人推向沒有
防護的路徑。**

切法：**唯讀回落，寫入不回落**。五個唯讀工具的最壞後果是讀不到資料；
`jatos_import_study` 維持只收參數，因為憑證與 `JATOS_ALLOW_DEPLOY` 是兩道獨立的閘。

⚠️ 本檔一律使用**合成**憑證檔與合成 token，絕不讀 repo 外那份真的 `JATOS_tokens.txt`。
"""
import json

import httpx
import pytest

from jatos_mcp import server as srv

FAKE_TOKEN = "jap_FAKE0000000000000000000000000000TEST"
OTHER_TOKEN = "jap_FAKE1111111111111111111111111111TEST"
BASE = "http://127.0.0.1:9000"

# 現有 JATOS_tokens.txt 的區塊格式（合成內容，含刻意的到期註記）
CRED_FILE = f"""JATOS API token 不可存放於 repo。

工作用tokens列表

- local
  url: http://127.0.0.1:9000/
{FAKE_TOKEN}
20260822 created, 30 days expired

- remote
  url: https://jatos.example.org/
{OTHER_TOKEN}
token will be expired 30 days after 2026/08/23
"""


@pytest.fixture
def cred_file(tmp_path, monkeypatch):
    p = tmp_path / "creds.txt"
    p.write_text(CRED_FILE, encoding="utf-8")
    monkeypatch.setenv("JATOS_CREDENTIALS_FILE", str(p))
    monkeypatch.delenv("JATOS_TOKEN", raising=False)
    return p


@pytest.fixture
def no_source(monkeypatch):
    monkeypatch.delenv("JATOS_CREDENTIALS_FILE", raising=False)
    monkeypatch.delenv("JATOS_TOKEN", raising=False)


class _Resp:
    def __init__(self, body=None, status=200):
        self._body = body if body is not None else {"data": []}
        self.status_code = status

    def raise_for_status(self):
        pass

    def json(self):
        return self._body


def _capture(monkeypatch):
    """記錄每次請求帶的 Authorization header。"""
    seen = []

    def fake_get(url, **k):
        seen.append((k.get("headers") or {}).get("Authorization", ""))
        return _Resp()

    monkeypatch.setattr(httpx, "get", fake_get)
    monkeypatch.setattr(httpx, "post", lambda url, **k: _Resp())
    return seen


# ── 解析器 ───────────────────────────────────────────────────

def test_parser_reads_the_existing_block_format(tmp_path):
    p = tmp_path / "c.txt"
    p.write_text(CRED_FILE, encoding="utf-8")

    entries = srv._parse_credentials_file(str(p))

    assert set(entries) == {"local", "remote"}, entries
    assert entries["local"]["token"] == FAKE_TOKEN
    assert entries["local"]["url"].rstrip("/") == BASE


# ── 唯讀工具可省略 token ─────────────────────────────────────

def test_readonly_tool_resolves_token_from_file(monkeypatch, cred_file):
    seen = _capture(monkeypatch)

    res = srv.list_jatos_studies(BASE, "")

    assert not (isinstance(res, list) and res and "error" in res[0]), res
    assert any(FAKE_TOKEN in h for h in seen), "未把解析到的 token 帶進請求"


def test_explicit_token_wins(monkeypatch, cred_file):
    """回歸：明示 token 時以參數為準，既有呼叫行為不變。"""
    seen = _capture(monkeypatch)

    srv.list_jatos_studies(BASE, "jap_EXPLICIT_PARAM_TOKEN_0000000000000")

    assert any("EXPLICIT_PARAM" in h for h in seen), seen
    assert not any(FAKE_TOKEN in h for h in seen), "不得以檔案覆蓋明示參數"


def test_study_url_resolves_token_from_file(monkeypatch, cred_file):
    """回歸（本機實測 2026-12-14）：get_jatos_study_url 的 token 原為必填且不走憑證解析，
    省略時送出 `Bearer ` 空值，httpx 以 Illegal header value 失敗。"""
    seen = _capture(monkeypatch)

    res = srv.get_jatos_study_url(BASE, study_uuid="no-such-uuid")

    assert seen and all(h == f"Bearer {FAKE_TOKEN}" for h in seen), seen
    assert res["ok"] is False and "not found" in res["error"]
    assert {"study_id", "study_uuid", "run_url", "jatos_gui_url"} <= set(res)


def test_study_url_without_any_source_never_sends_empty_bearer(monkeypatch, no_source):
    seen = _capture(monkeypatch)

    res = srv.get_jatos_study_url(BASE, "", "some-uuid")

    assert seen == [], "沒有憑證時不得發出請求"
    assert res["ok"] is False and res["run_url"] is None
    assert "未設定" in json.dumps(res, ensure_ascii=False)


# ── 寫入工具不得回落 ─────────────────────────────────────────


# ── 五種失敗原因互異 ─────────────────────────────────────────

def test_no_source_configured_is_distinguishable(monkeypatch, no_source):
    res = srv.list_jatos_studies(BASE, "")
    msg = json.dumps(res, ensure_ascii=False)

    assert "未設定" in msg, msg


def test_source_lacks_this_server_lists_names_not_secrets(monkeypatch, cred_file):
    res = srv.list_jatos_studies("https://nowhere.example.org", "")
    msg = json.dumps(res, ensure_ascii=False)

    assert "local" in msg and "remote" in msg, msg
    assert FAKE_TOKEN not in msg and OTHER_TOKEN not in msg, "訊息洩漏了 token"
    assert "jap_" not in msg, "訊息含 token 前綴"
    # 與「未設定來源」必須不同
    assert "未設定" not in msg, msg


def test_unreadable_source_names_path_only(monkeypatch, tmp_path):
    missing = tmp_path / "nope.txt"
    monkeypatch.setenv("JATOS_CREDENTIALS_FILE", str(missing))
    monkeypatch.delenv("JATOS_TOKEN", raising=False)

    res = srv.list_jatos_studies(BASE, "")
    msg = json.dumps(res, ensure_ascii=False)

    assert "nope.txt" in msg, msg
    assert "jap_" not in msg, msg


# ── JATOS_TOKEN 只屬於 JATOS_URL（openspec: bind-env-token-to-its-server）──

ELSEWHERE = "https://nowhere.example.org"


@pytest.fixture(params=["no_file", "file_without_match"])
def env_token(request, monkeypatch, tmp_path):
    """JATOS_TOKEN 已設；憑證檔未設，或已設但沒有受測的伺服器。兩條路徑規則相同。"""
    if request.param == "no_file":
        monkeypatch.delenv("JATOS_CREDENTIALS_FILE", raising=False)
    else:
        p = tmp_path / "creds.txt"
        p.write_text(f"- other\n  url: https://other.example.org/\n{OTHER_TOKEN}\n", encoding="utf-8")
        monkeypatch.setenv("JATOS_CREDENTIALS_FILE", str(p))
    monkeypatch.setenv("JATOS_TOKEN", FAKE_TOKEN)
    monkeypatch.delenv("JATOS_URL", raising=False)
    return monkeypatch


@pytest.mark.parametrize("jatos_url", [BASE, BASE + "/", BASE + "/jatos", "http://localhost:9000"])
def test_env_token_is_used_for_its_own_server(env_token, jatos_url):
    env_token.setenv("JATOS_URL", jatos_url)
    seen = _capture(env_token)

    srv.list_jatos_studies(BASE, "")

    assert seen and all(h == f"Bearer {FAKE_TOKEN}" for h in seen), seen


@pytest.mark.parametrize("called", [
    ELSEWHERE,
    "http://127.0.0.1:9999",             # 不同 port
    "https://127.0.0.1:9000",            # 不同 scheme
    "http://127.0.0.1:9000.example.org",  # 只有前綴相同
    "http://127.0.0.1:9000@example.org",  # 真正的 host 在 @ 之後
])
def test_env_token_never_goes_to_another_server(env_token, called):
    env_token.setenv("JATOS_URL", BASE)
    seen = _capture(env_token)

    res = srv.list_jatos_studies(called, "")

    assert seen == [], "JATOS_TOKEN 被送往 JATOS_URL 以外的伺服器"
    assert "error" in res[0] and "JATOS_URL" in res[0]["error"], res
    assert "jap_" not in json.dumps(res, ensure_ascii=False)


@pytest.mark.parametrize("unset", [None, "", "  "])
def test_env_token_without_a_server_is_not_used(env_token, unset):
    if unset is not None:
        env_token.setenv("JATOS_URL", unset)
    seen = _capture(env_token)

    res = srv.list_jatos_studies(BASE, "")

    assert seen == [], "不知道 JATOS_TOKEN 屬於哪台伺服器時不得送出"
    assert "error" in res[0] and "JATOS_URL" in res[0]["error"], res
    assert "jap_" not in json.dumps(res, ensure_ascii=False)


def test_missing_url_and_mismatch_are_distinguishable(env_token):
    _capture(env_token)
    missing = srv.list_jatos_studies(ELSEWHERE, "")[0]["error"]
    env_token.setenv("JATOS_URL", BASE)
    mismatch = srv.list_jatos_studies(ELSEWHERE, "")[0]["error"]

    assert missing != mismatch


def test_file_entry_wins_over_env_token(monkeypatch, cred_file):
    monkeypatch.setenv("JATOS_TOKEN", OTHER_TOKEN)
    monkeypatch.setenv("JATOS_URL", BASE)
    seen = _capture(monkeypatch)

    srv.list_jatos_studies(BASE, "")

    assert seen and all(h == f"Bearer {FAKE_TOKEN}" for h in seen), seen


# ── 憑證不得外洩 ─────────────────────────────────────────────

def test_token_never_appears_in_response(monkeypatch, cred_file):
    _capture(monkeypatch)

    res = srv.list_jatos_studies(BASE, "")

    assert FAKE_TOKEN not in json.dumps(res, ensure_ascii=False)


def test_token_never_appears_in_audit(monkeypatch, cred_file, tmp_path):
    log = tmp_path / "audit.jsonl"
    monkeypatch.setenv("JATOS_MCP_AUDIT_LOG", str(log))
    _capture(monkeypatch)

    srv.list_jatos_studies(BASE, "")

    if log.exists():
        assert FAKE_TOKEN not in log.read_text("utf-8")


# ── 到期註記不得當事實 ───────────────────────────────────────

def test_expiry_annotation_is_ignored(monkeypatch, cred_file):
    """檔案裡寫著 `30 days expired`，但可用與否只能由伺服器說。

    人維護的註記會漂移——同一份憑證的效期在憑證檔與 CLAUDE.md 各說各話。
    """
    seen = _capture(monkeypatch)

    res = srv.list_jatos_studies(BASE, "")

    assert any(FAKE_TOKEN in h for h in seen), "不得因註記而拒絕使用該憑證"
    assert "expired" not in json.dumps(res, ensure_ascii=False).lower()


# ── loopback 別名 ────────────────────────────────────────────

LOOPBACK_FILE = f"""- local
  url: http://127.0.0.1:9000/
{FAKE_TOKEN}
"""


@pytest.mark.parametrize("called_as", [
    "http://localhost:9000",
    "http://localhost:9000/jatos",
    "http://127.0.0.1:9000",
    "http://[::1]:9000",
])
def test_loopback_aliases_match_the_same_entry(monkeypatch, tmp_path, called_as):
    """憑證檔寫 `127.0.0.1`，而本專案的指引是用 `localhost` 呼叫——開箱即撞。

    真的 `JATOS_tokens.txt` 的 local 條目就是 `http://127.0.0.1:9000/`，
    而記憶 `localhost-not-127-in-sandbox` 要求從沙箱 shell 用 `localhost`。
    兩者指同一台機器，不該因為寫法不同而查不到憑證。
    僅限 loopback 這個有界的等價類，不做一般性的 DNS 解析。
    """
    p = tmp_path / "c.txt"
    p.write_text(LOOPBACK_FILE, encoding="utf-8")
    monkeypatch.setenv("JATOS_CREDENTIALS_FILE", str(p))
    monkeypatch.delenv("JATOS_TOKEN", raising=False)
    seen = _capture(monkeypatch)

    srv.list_jatos_studies(called_as, "")

    assert any(FAKE_TOKEN in h for h in seen), f"{called_as} 未對上 127.0.0.1 的條目"


def test_different_port_is_not_the_same_server(monkeypatch, tmp_path):
    """等價只到 host，不跨 port——不同 port 是不同伺服器。"""
    p = tmp_path / "c.txt"
    p.write_text(LOOPBACK_FILE, encoding="utf-8")
    monkeypatch.setenv("JATOS_CREDENTIALS_FILE", str(p))
    monkeypatch.delenv("JATOS_TOKEN", raising=False)

    res = srv.list_jatos_studies("http://localhost:9999", "")

    assert isinstance(res, list) and "error" in res[0], res
    assert "沒有這台" in res[0]["error"], res
