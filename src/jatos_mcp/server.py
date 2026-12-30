# jatos-mcp -- script-type agnostic MCP/CLI toolset for JATOS.
# Copyright 2026 Sau-Chin Chen
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# Ported from opensesame-osweb-mcp (opensesame-mcp/src/opensesame_mcp/server.py,
# commit 85948cf) and relicensed under Apache-2.0 by the copyright holder
# (openspec: add-jatos-study-toolset, design D8, ruling of 2026-12-14).

import json as _json
import os
from pathlib import Path
from typing import NamedTuple

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.prompts import base
from pydantic import Field

mcp = FastMCP("jatos-mcp")


@mcp.tool()
def get_jatos_status(url: str, token: str = "") -> dict:
    """確認 JATOS 連線狀態。

    回傳 api_version, token_name, study_count；連線失敗時回傳 error。
    """
    import httpx
    url = _jatos_base(url)  # harden-jatos-client：尾斜線／/jatos 後綴由工具吸收

    token, _cred_err = _resolve_jatos_token(url, token)
    if _cred_err:
        return {"ok": False, "error": _cred_err}

    headers = {"Authorization": f"Bearer {token}",
               "Accept": "application/json"}
    try:
        r_token = httpx.get(f"{url}/jatos/api/v1/admin/token",
                            headers=headers, timeout=10)
        r_token.raise_for_status()
        token_data = r_token.json().get("data", {})

        r_studies = httpx.get(f"{url}/jatos/api/v1/studies/properties",
                              headers=headers, timeout=10)
        r_studies.raise_for_status()
        studies = r_studies.json().get("data", [])

        return {
            "ok": True,
            "api_version": r_token.json().get("apiVersion"),
            "token_name": token_data.get("name"),
            "token_active": token_data.get("active"),
            "study_count": len(studies),
            "server": url,
        }
    except Exception as e:
        return {"ok": False, "error": _jatos_exc_text(e)}


@mcp.tool()
def list_jatos_studies(url: str, token: str = "") -> list[dict]:
    """列出 JATOS 上所有 study 的 id、uuid、title 與 locked（鎖定的 study 不能更新或刪除，須由人解鎖）。"""
    import httpx
    url = _jatos_base(url)  # harden-jatos-client：尾斜線／/jatos 後綴由工具吸收

    token, _cred_err = _resolve_jatos_token(url, token)
    if _cred_err:
        return [{"error": _cred_err}]

    headers = {"Authorization": f"Bearer {token}",
               "Accept": "application/json"}
    try:
        r = httpx.get(f"{url}/jatos/api/v1/studies/properties",
                      headers=headers, timeout=10)
        r.raise_for_status()
        return [
            {"id": s.get("id"), "uuid": s.get("uuid"), "title": s.get("title"),
             "locked": s.get("locked")}
            for s in r.json().get("data", [])
        ]
    except Exception as e:
        return [{"error": _jatos_exc_text(e)}]


def _audit(tool: str, event: str, args: dict) -> None:
    """將 agent 邊界事件（拒絕／刪除／部署）寫入稽核 log（JSON Lines，UTF-8）。

    路徑取自環境變數 JATOS_MCP_AUDIT_LOG，未設定時預設
    ``~/.jatos-mcp/audit.jsonl``（父目錄不存在則建立）。
    args 中任何鍵名含 "token"（不分大小寫）一律遮蔽為 "***"，避免憑證外洩。
    稽核本身失敗（例如路徑不可寫）絕不可讓呼叫端的工具跟著失敗，
    故整段包在 try/except Exception: pass。
    """
    import json as _json_mod
    from datetime import datetime, timezone

    try:
        log_path_str = os.environ.get("JATOS_MCP_AUDIT_LOG", "")
        log_path = Path(log_path_str) if log_path_str else Path.home() / ".jatos-mcp" / "audit.jsonl"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        safe_args = {k: ("***" if "token" in k.lower() else v) for k, v in args.items()}
        line = _json_mod.dumps(
            {
                "ts": datetime.now(timezone.utc).isoformat(),
                "tool": tool,
                "event": event,
                "args": safe_args,
            },
            ensure_ascii=False,
        )
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _parse_credentials_file(path: str) -> dict:
    """憑證檔 → `{name: {"url":…, "token":…}}`（薄封裝，見 `_credentials`）。"""
    # 先相對、失敗回退絕對：`.mcp.json` 以**腳本**啟動（`python .../server.py`），
    # 此時 `__package__` 為空、套件目錄又無 `__init__.py`，相對匯入必拋
    # `attempted relative import with no known parent package`（BUG-019）。
    # pytest 以套件語意載入所以看不見——測試環境與交付環境的 import 語意不同。
    # 腳本啟動時 Python 會把腳本所在目錄放進 sys.path，故絕對匯入在該模式下可用。
    try:
        from ._credentials import parse_credentials_file
    except ImportError:
        from _credentials import parse_credentials_file
    return parse_credentials_file(path)


def _resolve_jatos_token(url: str, token: str) -> tuple:
    """唯讀 JATOS 工具的憑證解析 → `(token, error)`；error 非 None 時不得發請求。

    唯讀工具與 `import_jatos_study` 共用。原專案的匯入刻意不解析憑證（憑證與
    `JATOS_ALLOW_DEPLOY` 是兩道獨立的閘，須由使用者單獨裁定）；csc 於 2026-12-15 裁定
    本工具集的匯入可以解析，部署由 `JATOS_ALLOW_DEPLOY` 這道人開的閘把關。
    """
    # 先相對、失敗回退絕對：`.mcp.json` 以**腳本**啟動（`python .../server.py`），
    # 此時 `__package__` 為空、套件目錄又無 `__init__.py`，相對匯入必拋
    # `attempted relative import with no known parent package`（BUG-019）。
    # pytest 以套件語意載入所以看不見——測試環境與交付環境的 import 語意不同。
    # 腳本啟動時 Python 會把腳本所在目錄放進 sys.path，故絕對匯入在該模式下可用。
    try:
        from ._credentials import resolve_token
    except ImportError:
        from _credentials import resolve_token
    return resolve_token(url, token)


def _jatos_base(url: str) -> str:
    """把使用者給的 JATOS 網址正規化成**伺服器根**（供內部接 /jatos/api/v1/...）。

    剝掉尾斜線與尾端獨立的 `/jatos` 節段。要求呼叫端自己傳對形狀不是可行的契約：
    尾斜線正是複製網址時最自然的產物（瀏覽器網址列、GUI 連結、文件裡的 markdown
    link 都會帶），而 `https://h/` 會組成 `https://h//jatos/api/v1/...` → JATOS 回 **404**，
    與 token 失效、權限不足、study 不存在的症狀完全無從分辨。
    """
    u = (url or "").strip().rstrip("/")
    if u.endswith("/jatos"):
        u = u[: -len("/jatos")].rstrip("/")
    return u


def _jatos_http_error(resp, prefix: str = "") -> str:
    """組出含 HTTP 狀態碼**與** JATOS 自身 error body 的錯誤字串。

    JATOS 把可行動的原因寫在 body、不寫在狀態列。代表案例是 Windows 上 temp 與
    study_assets_root 不同磁碟時的跨磁碟 rename 失敗——回的是裸 500，真正的
    `{"code":"IO_ERROR", ...}` 只在 body 裡，而解法是一行 jatos.conf 的 tmpPath。
    只回報狀態碼的話，呼叫端得自己用 curl 重打一次才能開始診斷。
    """
    body = ""
    try:
        body = (resp.text or "").strip()
    except Exception:
        body = ""
    if len(body) > 800:
        body = body[:800] + "…（已截斷）"
    status = getattr(resp, "status_code", "?")
    parts = [p for p in (prefix, f"HTTP {status}", body) if p]
    return "：".join(parts) if len(parts) > 1 else (parts[0] if parts else "")


def _jatos_exc_text(e, prefix: str = "") -> str:
    """例外 → 錯誤字串；若是 HTTP 狀態錯誤，帶出 JATOS 自身的 error body。

    `raise_for_status()` 拋的 `HTTPStatusError` 訊息只有狀態碼與 URL，body 被丟掉。
    非 HTTP 例外（連線失敗、逾時）沒有 body 可帶，照原樣回報。
    """
    resp = getattr(e, "response", None)
    if resp is not None and getattr(resp, "status_code", None) is not None:
        return _jatos_http_error(resp, prefix)
    return f"{prefix}：{e}" if prefix else str(e)




def _jatos_refusal(text: str, *, study_uuid=None) -> dict:
    """建立 jatos_* 工具的統一拒絕回應：isError + 五個 JATOS 欄位齊全（皆為 None/False）。

    供新的拒絕路徑（部署能力閘、覆蓋閘、pre-flight 失敗）使用；
    既有 inline 的 isError literal 不在此次重構範圍內，不動。
    """
    return {
        "isError": True,
        "content": [{"type": "text", "text": text}],
        "ok": False,
        "error": text,
        "study_id": None,
        "study_uuid": study_uuid,
        "run_url": None,
        "jatos_gui_url": None,
    }


# ── batch-aware-study-links：worker type 常數與 batch 讀取 ─────────────────────
# `Batch.allowedWorkerTypes` 存的是各 Worker 類別的 `WORKER_TYPE` 常數，**不是** GUI 標籤。
# 兩者只有 MTurk 不一致（常數 "MT"／UI "MTurk"），足以讓以標籤做集合比對的程式靜默漏判，
# 故一律以常數比對、另外附上標籤供人閱讀。（JATOS v3.9.4 `models/common/workers/*.java`）
_JATOS_WORKER_LABELS = {
    "PersonalSingle": "Personal Single",
    "PersonalMultiple": "Personal Multiple",
    "GeneralSingle": "General Single",
    "GeneralMultiple": "General Multiple",
    "MT": "MTurk",
}


def _jatos_batch_list(url: str, token: str, study_id) -> tuple:
    """GET /studies/{id}/properties?withBatchProperties=true → (batches, error)。

    batch 可經 REST 讀寫（API 1.1.0），本工具集依政策只讀。早期把「不建立」誤當成「讀不到」，
    導致三處 `/studies/properties` 呼叫都不帶查詢參數，整個 batch 維度看不見。

    回傳的順序即 `Study.batchList` 的順序（`@OrderColumn(name = "batchList_order")`），
    而 `Study.getDefaultBatch()` 就是 `batchList.get(0)`——也就是取碼時省略 `batchId` 的落點。
    讀不到時回 `([], 錯誤字串)`：batch 資訊是判斷用的輔助，不是連結的否決權。
    """
    import httpx

    try:
        r = httpx.get(
            f"{url}/jatos/api/v1/studies/{study_id}/properties",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            params={"withBatchProperties": "true"},
            timeout=10,
        )
        r.raise_for_status()
        body = r.json()
    except Exception as e:
        return [], _jatos_exc_text(e)

    # 回應是 `{"apiVersion": ..., "data": {...}}`，batch 陣列的鍵名為 **`batches`**。
    # 不是 `batchList`——那是 Java 端的欄位名（`Study.batchList`），序列化後不同名。
    # 由模型欄位名推 JSON 鍵名會推錯，這點是對 local JATOS 實測才發現的；
    # 兩個名字都收，以防跨版本差異。
    data = body.get("data", body) if isinstance(body, dict) else body
    raw = []
    if isinstance(data, dict):
        raw = data.get("batches") or data.get("batchList") or []
    out = []
    for i, b in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(b, dict):
            continue
        types = [str(t) for t in (b.get("allowedWorkerTypes") or [])]
        out.append({
            "batch_id": b.get("id"),
            "title": b.get("title"),
            "active": bool(b.get("active", True)),
            "is_default": i == 0,
            "active_worker_types": types,
            "active_worker_labels": [_JATOS_WORKER_LABELS.get(t, t) for t in types],
            # add-jatos-properties-read：其餘 batch 屬性（唯讀；編輯在 JATOS 網頁上，design D7）
            "uuid": b.get("uuid"),
            "maxActiveMembers": b.get("maxActiveMembers"),
            "maxTotalMembers": b.get("maxTotalMembers"),
            "maxTotalWorkers": b.get("maxTotalWorkers"),
            "comments": b.get("comments"),
            "batch_input": _parse_input(b.get("batchInput")),
        })
    return out, None


def _parse_input(raw):
    try:
        from .properties import parse_input
    except ImportError:  # started as a script (BUG-019)
        from properties import parse_input
    return parse_input(raw)


def _jatos_worker_type_blocked(url: str, token: str, study_id, batch_id, worker_type):
    """該 batch 是否未啟用此 worker type → 回人話原因字串；已啟用或無從判斷回 None。

    **JATOS 不會替我們擋。** `StudyLinkService.getGeneralRun` 完全不看 `allowedWorkerTypes`，
    對一個已停用 General Multiple 的 batch 索取該型態的碼，照樣建立並回傳一個 study code；
    那條連結要到受試點開、被 Publix 拒絕時才會現形。所以「型態是否啟用」只能由這一層
    自己讀 batch properties 判定——這也是為什麼判斷失敗時回 None（放行）而不是擋下：
    讀不到 batch 資訊是便利性損失，不該升級成拒發連結。
    """
    batches, err = _jatos_batch_list(url, token, study_id)
    if err or not batches:
        return None
    target = None
    if batch_id in (None, ""):
        target = next((b for b in batches if b["is_default"]), batches[0])
    else:
        target = next((b for b in batches if str(b["batch_id"]) == str(batch_id)), None)
    if target is None:
        return f"batch {batch_id} 不屬於 study {study_id}（該 study 的 batch：" \
               f"{[b['batch_id'] for b in batches]}）"
    if worker_type in target["active_worker_types"]:
        return None
    label = _JATOS_WORKER_LABELS.get(worker_type, worker_type)
    return (
        f"batch {target['batch_id']}（{target['title']}）未啟用 {worker_type}（{label}）；"
        f"該 batch 目前啟用：{target['active_worker_labels'] or '（無）'}。"
        f"JATOS 仍會為停用型態發出 study code，但該連結在受試端會被拒絕，故不回傳。"
    )


def _jatos_study_code(url: str, token: str, study_id, worker_type: str = "GeneralMultiple",
                      batch_id=None):
    """GET /jatos/api/v1/studies/{id}/studyCodes?type=...[&batchId=...] → study code。

    JATOS REST v1.0.1 端點（權威來源：JATOS v3.9.4 `jatos-api.yaml`，`info.version: 1.0.1`；
    參數的名稱、可選性與預設值見同版 `modules/gui/conf/gui.routes`，OpenAPI 摘要沒有這層）。
    簽章為 `getStudyCodes(id, batchId: Option[Long], type, comment, amount)`：`batchId` 省略時
    `StudyLinkService` 落到 `study.getDefaultBatch()`，**不是**呼叫端指定的那一批。
    回應形狀容忍三種：`{"data": [code]}`（官方 OpenAPI）、bare list、bare string。
    取不到 code 一律回 None——寧可缺連結，也不給會 400 的舊制連結。
    """
    import httpx
    url = _jatos_base(url)  # harden-jatos-client：尾斜線／/jatos 後綴由工具吸收

    params = {"type": worker_type}
    if batch_id not in (None, ""):
        params["batchId"] = batch_id
    try:
        r = httpx.get(
            f"{url}/jatos/api/v1/studies/{study_id}/studyCodes",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            params=params,
            timeout=10,
        )
        r.raise_for_status()
        body = r.json()
    except Exception:
        return None

    if isinstance(body, dict):
        body = body.get("data")
    if isinstance(body, list):
        body = body[0] if body else None
    if isinstance(body, str) and body:
        return body
    return None


def _jatos_run_url(url: str, token: str, study_id, batch_id=None,
                   worker_type: str = "GeneralMultiple"):
    """受試連結＝`{url}/publix/{studyCode}`（JATOS Study Links）。回 (run_url, code, error)。

    **連結屬於 batch，不屬於 study。** 呼叫端指名了 batch（例如結果查詢帶 `batch_id`），
    這裡就必須帶著同一個 batch 去取碼；否則回應會是「資料出自這一批、連結指向那一批」，
    而 payload 裡完全看不出來——比連結壞掉更難發現。

    不得回退為舊制 `/publix/{id 或 uuid}/start?batchId=1&generalMultiple`：該格式被目標
    JATOS 以 400 拒絕，且 `batchId=1` 誤把 batch id 當固定值。

    取不到 code 時 `run_url` 為 None，第三個回傳值說明是哪一種：worker type 在該 batch
    被停用、batch 不屬於此 study、或取碼本身失敗。一律回 None 而不分流，會讓這三者與
    token 失效、study 不存在呈現同一個症狀。
    """
    url = _jatos_base(url)  # harden-jatos-client：尾斜線／/jatos 後綴由工具吸收
    blocked = _jatos_worker_type_blocked(url, token, study_id, batch_id, worker_type)
    if blocked:
        return None, None, blocked
    code = _jatos_study_code(url, token, study_id, worker_type=worker_type, batch_id=batch_id)
    if not code:
        scope = f"batch {batch_id} 的 " if batch_id not in (None, "") else ""
        return None, None, f"取不到{scope}{worker_type} study code（端點不可用、回應為空或連線失敗）"
    return f"{url}/publix/{code}", code, None



@mcp.tool()
def get_jatos_study_url(url: str, token: str = "", study_uuid: str = "", batch_id: str = "",
                        worker_type: str = "GeneralMultiple") -> dict:
    """取得指定 study 的 run URL，並確認 study 在伺服器上存在。

    batch_id 留空時落到該 study 的預設 batch（`Study.batchList[0]`），行為與本參數存在前相同。
    指定 batch_id 時，回傳的連結屬於該 batch；若該 batch 未啟用 worker_type，
    run_url 為 None 並在 run_url_error 說明原因（JATOS 端不會擋，見 `_jatos_run_url`）。

    token 可省略：與其他唯讀工具一樣由 `JATOS_CREDENTIALS_FILE`／`JATOS_TOKEN` 解析
    （後者只用於 `JATOS_URL` 指定的伺服器）。
    （本機實測 2026-12-14：省略時曾送出 `Bearer ` 空值，httpx 以 Illegal header value 失敗。）
    """
    import httpx
    url = _jatos_base(url)  # harden-jatos-client：尾斜線／/jatos 後綴由工具吸收
    nulls = {"study_id": None, "study_uuid": study_uuid or None, "run_url": None,
             "jatos_gui_url": None, "run_url_error": None}
    token, _cred_err = _resolve_jatos_token(url, token)
    if _cred_err:
        return {"ok": False, "error": _cred_err, **nulls}
    if not study_uuid:
        return {"ok": False, "error": "study_uuid is required", **nulls}

    headers = {"Authorization": f"Bearer {token}",
               "Accept": "application/json"}
    try:
        # 找到對應的 study id
        r = httpx.get(f"{url}/jatos/api/v1/studies/properties",
                      headers=headers, timeout=10)
        r.raise_for_status()
        studies = r.json().get("data", [])
        matched = next((s for s in studies if s.get("uuid") == study_uuid), None)
        if not matched:
            return {"ok": False, "error": f"study uuid {study_uuid!r} not found on server", **nulls}
        study_id = matched["id"]
        run_url, study_code, run_url_error = _jatos_run_url(
            url, token, study_id, batch_id=batch_id, worker_type=worker_type)
        return {
            "ok": True,
            "study_id": study_id,
            "study_uuid": study_uuid,
            "title": matched.get("title"),
            "run_url": run_url,
            "study_code": study_code,
            "run_url_error": run_url_error,
            "jatos_gui_url": f"{url}/jatos/user#study/{study_id}",
        }
    except Exception as e:
        return {"ok": False, "error": _jatos_exc_text(e), **nulls}


@mcp.tool()
def list_jatos_batches(url: str, token: str = "", study_uuid_or_id: str = "") -> dict:
    """列出某 study 底下的 batch，以及各 batch 目前啟用的 worker type。

    一個 study 底下可有多個 batch，每個 batch 各自持有五種 worker type
    （Personal Single／Personal Multiple／General Single／General Multiple／MTurk），
    **每一種都能獨立開關**，各自有自己的 study link 與 results。batch 是連結與結果的
    歸屬單位，不是分組標籤：同一個 study 的兩個 batch 常常連可用的連結型態都不同。

    沒有這個工具，呼叫端無從得知某個 batch 到底發得出哪一種連結，於是一個 None 的
    run_url 與連線失敗、token 失效、study 不存在長得完全一樣。

    唯讀：只發 GET，不建立、不啟用、不停用任何東西（API 1.1.0 做得到，
    本工具集依政策不做）。`is_default` 標記 `Study.batchList[0]`，即取碼時省略 batchId 的落點。
    `active_worker_types` 是 JATOS 的 `WORKER_TYPE` 常數（MTurk 為 "MT"），
    `active_worker_labels` 是對應的 GUI 標籤。
    """
    url = _jatos_base(url)  # harden-jatos-client：尾斜線／/jatos 後綴由工具吸收
    token, _cred_err = _resolve_jatos_token(url, token)
    if _cred_err:
        return {"ok": False, "error": _cred_err, "batches": [], "study_id": None,
                "study_uuid": None, "run_url": None, "jatos_gui_url": None,
                "run_url_error": None}
    # with_run_url=False：見 _jatos_resolve_study 的說明——取碼會在伺服器上建立 StudyLink，
    # 那不是一個發現工具該做的事。故本工具不回 run_url（需要連結請用 get_jatos_study_url）。
    resolved = _jatos_resolve_study(url, token, study_uuid_or_id, with_run_url=False)
    jf = {k: resolved.get(k) for k in
          ("study_id", "study_uuid", "run_url", "jatos_gui_url", "run_url_error")}
    if not resolved.get("ok"):
        return {"ok": False, "error": resolved.get("error", "study not found"),
                "batches": [], **jf}

    batches, err = _jatos_batch_list(url, token, resolved["study_id"])
    if err:
        return {"ok": False, "error": f"無法讀取 batch properties：{err}",
                "batches": [], **jf}
    return {
        "ok": True,
        "title": resolved.get("title"),
        "batch_count": len(batches),
        "batches": batches,
        **jf,
    }


@mcp.tool()
def get_jatos_study_properties(url: str, token: str = "", study_uuid_or_id: str = "") -> dict:
    """讀取一個 study 的完整屬性：study 本身、每個 component、每個 batch（唯讀）。

    只發一個 GET：`GET /studies/{id 或 uuid}/properties?withComponentProperties=true&withBatchProperties=true`，
    不讀整個帳號的 study 清單。不寫入、不取 study code，所以 `run_url` 恆為 null；
    要受試連結請用 get_jatos_study_url。

    回傳：
    - `study`：title、description、locked、active、groupStudy、linearStudy、allowPreview、dirName、
      comments、endRedirectUrl、studyEntryMsg、`study_input`（`raw` 原樣字串＋`value` 解析後的 JSON）。
      endRedirectUrl 等六項是 import_jatos_study 刻意保留的線上設定，這裡看得到它們目前的值。
    - `components`：每個的 id、uuid、title、htmlFilePath、active、reloadable、comments、`component_input`。
    - `batches`：每個的 id、uuid、title、active、is_default、人數上限（maxActiveMembers、
      maxTotalMembers、maxTotalWorkers）、allowedWorkerTypes、comments、`batch_input`。
    - `member_count`：study 成員人數。不回使用者名稱（常是電子郵件）。
    - `missing_fields`：伺服器沒有回傳的欄位。它們在結果裡是 null，但意思是「不知道」，不是「值為空」。

    編輯這些屬性請在 JATOS 網頁上進行：jatos-mcp 刻意不提供（design D7 與已知限制），
    雖然 JATOS API 1.1.0 有 PATCH 端點。openspec: add-jatos-properties-read。
    """
    import re

    import httpx

    url = _jatos_base(url)
    nulls = {"study_id": None, "study_uuid": None, "run_url": None, "jatos_gui_url": None,
             "run_url_error": None}
    ref = str(study_uuid_or_id if study_uuid_or_id is not None else "").strip()
    # ref 會成為網址路徑的一段；空值或 `..`、`?` 會改變請求的對象。
    if not re.fullmatch(r"[0-9A-Za-z-]+", ref):
        return {"ok": False, "error": "study_uuid_or_id 須為 study 的 id 或 uuid（僅限英數字與連字號）", **nulls}
    token, _cred_err = _resolve_jatos_token(url, token)
    if _cred_err:
        return {"ok": False, "error": _cred_err, **nulls}
    try:
        r = httpx.get(
            f"{url}/jatos/api/v1/studies/{ref}/properties",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            params={"withComponentProperties": "true", "withBatchProperties": "true"},
            timeout=15,
        )
        r.raise_for_status()
        body = r.json()
    except Exception as e:
        return {"ok": False, "error": f"無法讀取 study properties：{_jatos_exc_text(e)}", **nulls}
    try:
        from .properties import normalize_study_properties
    except ImportError:  # started as a script (BUG-019)
        from properties import normalize_study_properties
    data = body.get("data", body) if isinstance(body, dict) else body
    try:
        props = normalize_study_properties(data)
    except ValueError as e:
        return {"ok": False, "error": str(e), **nulls}
    s = props["study"]
    jf = {"study_id": s["study_id"], "study_uuid": s["uuid"], "run_url": None,
          "jatos_gui_url": f"{url}/jatos/user#study/{s['study_id']}", "run_url_error": _NO_STUDY_CODE}
    summary = (f"study {s['study_id']}「{s['title']}」：{len(props['components'])} 個 component、"
               f"{len(props['batches'])} 個 batch")
    return {"ok": True, "summary": summary, "api_version": body.get("apiVersion")
            if isinstance(body, dict) else None, **props, **jf}


# ── add-jatos-results-export：JATOS results 下載轉 CSV ＋ 發現工具 ＋ prompt ──────────
# 端點與 zip 結構經 JATOS_docs（Results-Archive-ZIP schema）＋本機 v1.0.1 實測確認：
#   POST /jatos/api/v1/results（Accept zip）→ 含 study_result_<x>/comp[-_]result_<y>/data.txt
#   ＋ root metadata.json（studyResults[].{id, studyState, workerId}）。資料 CSV 為 OpenSesame
#   風格攤平（JATOS 本身不輸出 data CSV，只有 zip/plain-text）；state 過濾為 client-side（端點
#   參數只有 result selector，無 state）。studyState 六態：PRE/STARTED/DATA_RETRIEVED/FINISHED/
#   ABORTED/FAIL。資料夾命名跨版本差異（comp-result hyphen 本機 vs comp_result underscore docs）
#   →只以 study_result_<id> 抓 result id、`*/data.txt` 泛匹配，不硬編 component 資料夾格式。

_JATOS_RESULT_META_COLS = ("jatos_result_id", "worker_id", "studyState")
# 附檔 <檔名>.results.csv 的欄位：每筆結果一列，含沒有留下資料的
_JATOS_RESULT_LIST_COLS = _JATOS_RESULT_META_COLS + ("row_count", "data_status", "list_complete")


_NO_STUDY_CODE = ("本工具刻意不取 study code：取碼並非唯讀動作"
                  "（JATOS 在該 batch／型態尚無 StudyLink 時會建立一筆），"
                  "發現工具不應在伺服器留下資料列。"
                  "需要受試連結請用 get_jatos_study_url（可帶 batch_id 與 worker_type）。")


def _jatos_resolve_study(url: str, token: str, study_uuid_or_id, batch_id=None,
                         worker_type: str = "GeneralMultiple",
                         with_run_url: bool = True) -> dict:
    """GET /studies/properties，以 uuid==arg 或 str(id)==str(arg) 比對，回五個 JATOS 欄位。
    not-found／連線錯誤 → ok:false、欄位 null、不 throw（lift 自 get_jatos_study_url）。

    batch_id 由呼叫端一路傳進來：結果查詢若已用 batch 過濾，連結就必須屬於同一個 batch。
    這裡曾是 batch 資訊的斷點——工具收到的 batch_id 只送進 /results，沒有送進取碼，
    於是回應同時帶著「這一批的資料」與「那一批的連結」。"""
    import httpx

    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    null_fields = {"study_id": None, "study_uuid": None, "run_url": None,
                   "jatos_gui_url": None, "run_url_error": None}
    try:
        r = httpx.get(f"{url}/jatos/api/v1/studies/properties", headers=headers, timeout=10)
        r.raise_for_status()
        studies = r.json().get("data", [])
        arg = str(study_uuid_or_id)
        matched = next(
            (s for s in studies if s.get("uuid") == arg or str(s.get("id")) == arg), None
        )
        if not matched:
            return {"ok": False, "error": f"study {study_uuid_or_id!r} not found on server", **null_fields}
        sid, suuid = matched["id"], matched.get("uuid")
        # with_run_url=False 給純發現用途：取碼**不是**唯讀動作。
        # `StudyLinkService.getGeneralRun` 在該 batch／型態尚無 StudyLink 時會建立一筆
        # （`orElseGet(() -> studyLinkDao.create(...))`），所以一個「只發 GET」的工具
        # 仍可能在伺服器上留下資料列。發現工具不該有這種副作用。
        if with_run_url:
            run_url, study_code, run_url_error = _jatos_run_url(
                url, token, sid, batch_id=batch_id, worker_type=worker_type)
        else:
            # 刻意不取碼也要說出來。`run_url_error` 存在的唯一理由，就是讓 null 的
            # `run_url` 分得出原因（連線失敗／token 失效／study 不存在／該 batch 未啟用
            # 此型態）。這裡是第五種：功能正常，只是依設計不取。讓它跟著 None，
            # 等於把唯一能行動的那一種，弄得跟四種不能行動的一模一樣。
            run_url, study_code = None, None
            run_url_error = _NO_STUDY_CODE
        return {
            "ok": True,
            "study_id": sid,
            "study_uuid": suuid,
            "title": matched.get("title"),
            "run_url": run_url,
            "study_code": study_code,
            "run_url_error": run_url_error,
            "jatos_gui_url": f"{url}/jatos/user#study/{sid}",
        }
    except Exception as e:
        return {"ok": False, "error": str(e), **null_fields}


def _flatten_context(ctx) -> dict:
    """`context` 巢狀鍵攤平成 `parent_subkey`（`screen.width` → `screen_width`）。

    比照 osweb `results.py` 的 `_flatten_dict`。context 帶的是這筆作答的採集條件——
    瀏覽器、螢幕幾何、作業系統、開始時間、JATOS 版本——線上施測要判斷一份作答
    合不合格，靠的就是這些；我們過去整組丟棄。
    """
    out: dict = {}
    for k, v in (ctx or {}).items():
        if isinstance(v, dict):
            for sk, sv in _flatten_context(v).items():
                out[f"{k}_{sk}"] = sv
        else:
            out[k] = v
    return out


def _parse_data_txt(raw: str) -> tuple:
    """一個 data.txt → `(rows, context, bad_lines)`。**解析失敗一律計數，絕不無聲丟棄。**

    JATOS 存的 `data.txt` 有兩種形態，第二種曾讓本函式整筆回 0 列（BUG-016）：

    1. 受試者按了「結束」→ 單行 `{"data": [...], "context": {...}}`。
    2. **沒按結束** → **未封閉的 JSON 陣列**：每列一行、開頭 `[{`、每行結尾逗號、
       **結尾沒有 `]`**。osweb 是逐列即時送回伺服器的，沒有 `endStudy` 就沒有收尾。

    形態 2 讓整份 `json.loads` 在最後一行炸掉，而舊的 JSONL 退路又讓每一行都因結尾
    那個逗號而解析失敗——失敗分支是 `except Exception: continue`，於是 181 行靜默消失。
    真檔實測：四筆 result 共 770 列，舊碼只給 354 列（流失 54%），且 `ok: true`、
    `row_count` 是個看起來完全正常的數字。**無聲正是它活這麼久的原因。**

    解法比照 osweb `results.py`：解析前先剝掉行首的 `[` 與行尾的 `,`／`]`。
    剝完仍失敗的行計入 `bad_lines` 由呼叫端回報，不得吞掉。

    ⚠️ **形態 2 不代表資料殘缺。** 真檔裡有一筆 235 列的完整作答（整份問卷一列不缺），
    只是受試者停在完成頁沒按按鈕。呼叫端不得因形態或 state 就視其為碎片。
    ⚠️ **`context` 只有形態 1 有**（envelope 是 `endStudy` 才包上去的），其缺席不是錯誤。
    """
    import json as _j

    ctx = None
    rows = None
    try:
        obj = _j.loads(raw)
        if isinstance(obj, dict) and isinstance(obj.get("data"), list):
            rows, ctx = obj["data"], obj.get("context")
        elif isinstance(obj, list):
            rows = obj
    except Exception:
        rows = None

    bad = 0
    if rows is None:
        rows = []
        for line in raw.splitlines():
            line = line.strip()
            # 只有 `[` 或 `]` 的行是陣列外殼，不是資料：受試者在第一個 trial 前離開時
            # data.txt 就只有 `[`。計成壞行會讓 bad_lines 等於空 result 數、誇大流失。
            if not line or line in ("[", "]"):
                continue
            # osweb parse_jatos_results：剝掉未封閉陣列的外殼再解析
            if line.startswith("[{"):
                line = line[1:]
            if line.endswith("},") or line.endswith("}]"):
                line = line[:-1]
            try:
                rows.append(_j.loads(line))
            except Exception:
                bad += 1

    out = []
    for rec in rows:
        if isinstance(rec, dict):
            # 丟空鍵 ""（JATOS 二進位殘鍵）
            out.append({k: v for k, v in rec.items() if k != ""})
        else:
            out.append({"value": rec})
    return out, ctx, bad


def _jatos_result_selector(url: str, token: str, study_id, study_uuid, batch_id) -> tuple:
    """組出 results 端點的 selector → `(params, error)`；error 非 None 時**不得發出請求**。

    JATOS 的 result selector 是**聯集後去重**，不是交集（實測 local，pinned 版本）：

        studyUuid=5                → 5 筆  ids=[13,14,15,16,17]
        batchId=14 only            → 1 筆  ids=[41]
        studyUuid=5 + batchId=14   → 6 筆  ids=[13,14,15,16,17,41]   ← 相加
        studyUuid=5 + batchId=5    → 5 筆                            ← 去重，batchId 無效果
        studyUuid=118 + batchId=82 → 9 筆全是 study 82 的資料

    所以「同時送 studyUuid 與 batchId」永遠不會縮小範圍：batch 在該 study 裡 → 聯集就是
    整個 study；batch 在別的 study → 那個 study 的資料被安靜混進來。**唯一能取得「就這一批」
    的形狀是只送 batchId。**

    而 API 不檢查 batchId 與 studyUuid 是否相關——打錯一個數字不會失敗，會成功並回傳
    別人研究的資料，且那些列格式完好、id 合理，寫進 CSV 之後再也分不出來。故本層必須
    自己驗歸屬。

    讀不到 batch 清單時**拒絕**，與取碼路徑相反：那裡讀不到只是少一條便利連結，
    這裡是可能交出別的研究的資料。
    """
    if not batch_id:
        return {"studyUuid": study_uuid}, None

    batches, err = _jatos_batch_list(url, token, study_id)
    if err:
        return None, (f"無法確認 batch {batch_id} 是否屬於 study {study_id}"
                      f"（batch 清單讀取失敗：{err}）。未經確認不得依 batch 匯出——"
                      f"JATOS 的 result selector 不檢查 batch 與 study 的關聯，"
                      f"錯誤的 batch id 會回傳別的研究的資料。")
    if not any(str(b["batch_id"]) == str(batch_id) for b in batches):
        known = [b["batch_id"] for b in batches]
        # 「不存在」與「屬於別的 study」後果不同，訊息不該混為一談：前者拿不到資料，
        # 後者會拿到別人的。我們只知道它不在本 study 的清單裡，故兩種都要提到。
        return None, (
            f"已拒絕：batch {batch_id} 不在 study {study_id} 的 batch 清單裡"
            f"（該 study 的 batch：{known}）。它可能不存在，也可能屬於另一個 study——"
            f"後者的後果是拿到別的研究的資料：JATOS 的 result selector 不檢查 batch 與 "
            f"study 的關聯，會照樣回傳該 batch 所屬 study 的結果，且格式完好、無從辨別。")
    return {"batchId": batch_id}, None


class _ResultsArchive(NamedTuple):
    """一份 results zip 攤平後的內容。權威集合是 metadata.json，不是「哪些資料檔存在」。"""
    records: list
    result_ids: list                    # 範圍內的每一筆結果，不論有沒有資料
    bad_lines: int
    results_without_rows: list          # 有資料檔，卻一列都沒進來（BUG-016）
    results_without_data_file: list     # 封存裡沒有任何資料檔（BUG-026）
    component_results_without_data_file: list
    metadata_unavailable: bool
    results_not_in_metadata: list       # 有資料檔，metadata 卻沒列出
    result_rows: list                   # 附檔的列
    renamed_columns: dict               # 與 JATOS 欄位同名的腳本變數 → 改用的欄名


def _free_script_names(names: set) -> dict:
    """與 JATOS 識別欄同名的腳本變數各改叫什麼。`names` 是所有列用到的變數名。

    識別欄必須是 JATOS 的值，否則受試者會對錯人；腳本的值也是資料，所以改名而不丟棄。
    新名字不得又撞上別的變數，故逐次再加前綴。
    """
    renamed: dict = {}
    for col in _JATOS_RESULT_META_COLS:
        if col in names:
            new = f"script_{col}"
            while new in names:
                new = f"script_{new}"
            renamed[col] = new
    return renamed


def _records_from_results_zip(zip_bytes: bytes, state_filter: str = "",
                             include_context: bool = True, component_filter: str = "") -> _ResultsArchive:
    """results zip → `_ResultsArchive`。篩選條件無法套用時 raise ArchiveRefused。

    每列前置 jatos_result_id/worker_id/studyState（自 zip 內 root metadata.json 依
    study_result_<id> join）。資料夾容忍 comp-result（hyphen）與 comp_result（underscore）
    （JATOS 版本差異）。

    結果集合取自 metadata.json：JATOS 不為沒有資料的 component result 建立任何項目，所以從
    data.txt 列舉會讓「開了頁面卻沒留下資料」的受試者整個消失，招募與流失的分母因此算錯。

    `component_filter`：JATOS 對 selector 取聯集，無法在伺服器端縮到一個 component，
    只能在這裡依 metadata 的 componentId 篩選。

    `include_context`：把該 result 的 context 攤平後補進它的每一列（預設開）。
    會加寬 header，故留給呼叫端關閉。

    與識別欄同名的變數改名後保留（`_free_script_names`），對應寫在 `renamed_columns`。
    """
    import io as _io
    import re as _re2
    import zipfile as _zip
    try:
        from .results_archive import ArchiveRefused, read_result_metadata, refuse_unusable_metadata
    except ImportError:
        from results_archive import ArchiveRefused, read_result_metadata, refuse_unusable_metadata

    zf = _zip.ZipFile(_io.BytesIO(zip_bytes))
    entries = []
    for name in sorted(n for n in zf.namelist() if n.endswith("data.txt")):
        m = _re2.search(r"study_result_(\d+)/comp[-_]result_(\d+)/data\.txt$", name.replace("\\", "/"))
        if m:
            entries.append((name, int(m.group(1)), int(m.group(2))))

    meta = read_result_metadata(zf)
    filters = " and ".join(f for f, on in (("state", state_filter), ("component_id", component_filter)) if on)
    refuse_unusable_metadata(meta, bool(entries), filters)

    scope: dict = {}        # result id → 範圍內的 component result id；None＝metadata 沒有記載
    unlisted: set = set()
    for rid, sr in (meta or {}).items():
        comps = sr.get("componentResults")
        if component_filter and (comps is None or any("componentId" not in c for c in comps)):
            raise ArchiveRefused(f"metadata.json does not say which component the data of result {rid} "
                                 "belongs to, so component_id cannot be applied; nothing was written")
        if state_filter and sr.get("studyState") != state_filter:
            continue
        if component_filter:
            comps = [c for c in comps if str(c["componentId"]) == component_filter]
            if not comps:
                continue
        scope[rid] = None if comps is None else {int(c["id"]) for c in comps}
    for _name, rid, crid in entries:
        sr = (meta or {}).get(rid)
        if meta is not None and (sr is None or (
                sr.get("componentResults") is not None
                and crid not in {int(c["id"]) for c in sr["componentResults"]})):
            unlisted.add(rid)
        if sr is None and not filters:
            scope.setdefault(rid, None)

    logged: list = []       # (result id, 該列的變數)
    bad_lines = 0
    rows_per_rid: dict = {}
    files_seen: set = set()
    for name, rid, crid in entries:
        if rid not in scope or (component_filter and crid not in scope[rid]):
            continue
        files_seen.add((rid, crid))
        rows, ctx, bad = _parse_data_txt(zf.read(name).decode("utf-8", "replace"))
        bad_lines += bad
        flat_ctx = _flatten_context(ctx) if (include_context and ctx) else {}
        rows_per_rid[rid] = rows_per_rid.get(rid, 0) + len(rows)
        logged += [(rid, {**flat_ctx, **rec}) for rec in rows]

    # 要看過所有列才知道哪些名字可用，同一個變數在每一列也才會是同一欄
    renamed = _free_script_names({k for _rid, rec in logged for k in rec})
    records = []
    for rid, rec in logged:
        sr = (meta or {}).get(rid, {})
        records.append({"jatos_result_id": rid, "worker_id": sr.get("workerId"),
                        "studyState": sr.get("studyState"),
                        **{renamed.get(k, k): v for k, v in rec.items()}})

    result_ids = sorted(scope)
    list_complete = "true" if meta is not None and not unlisted else "false"
    result_rows = []
    for rid in result_ids:
        sr = (meta or {}).get(rid, {})
        n = rows_per_rid.get(rid)
        result_rows.append({
            "jatos_result_id": rid, "worker_id": sr.get("workerId"), "studyState": sr.get("studyState"),
            "row_count": n or 0,
            "data_status": "no_data_file" if n is None else ("data" if n else "no_rows"),
            "list_complete": list_complete})
    return _ResultsArchive(
        records, result_ids, bad_lines,
        [r for r in result_ids if rows_per_rid.get(r) == 0],
        [r for r in result_ids if r not in rows_per_rid],
        [{"study_result_id": rid, "component_result_id": crid}
         for rid in result_ids for crid in sorted(scope[rid] or ()) if (rid, crid) not in files_seen],
        meta is None, sorted(unlisted), result_rows, renamed)


def _write_results_csv(path: Path, columns, rows: list) -> None:
    """UTF-8、逗號、全欄雙引號、header 首列；缺欄留空。"""
    import csv as _csv
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = _csv.DictWriter(f, fieldnames=columns, extrasaction="ignore", restval="",
                            quoting=_csv.QUOTE_ALL)
        w.writeheader()
        w.writerows(rows)


def _companion_path_error(path: Path) -> str | None:
    """附檔路徑上若已有不是本工具寫的東西，回錯誤訊息：使用者只指定了主 CSV，不該因此失去別的檔案。"""
    import csv as _csv
    if not path.exists():
        return None
    try:
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            if next(_csv.reader(f), None) == list(_JATOS_RESULT_LIST_COLS):
                return None
    except (OSError, _csv.Error) as e:
        return f"無法檢查既有的附檔 {path}（{type(e).__name__}）；未匯出。"
    return f"{path} 已存在，而且不是本工具寫的結果清單；為免覆蓋，未匯出。請改用別的 out_csv 檔名。"


@mcp.tool()
def export_jatos_results(url: str, token: str = "", study_uuid_or_id: str = "", out_csv: str = "",
                         batch_id: str = "", component_id: str = "", state: str = "",
                         include_context: bool = True, with_run_url: bool = False) -> dict:
    """下載某 JATOS study 的 results zip → 攤平為 OpenSesame 風格 CSV（UTF-8、逗號、全欄雙引號、
    header 首列、每 trial 一列、欄位＝metadata 三欄＋所有記錄變數的聯集；異質列缺欄留空）。

    metadata 三欄置前：jatos_result_id / worker_id / studyState（多受試者可追溯、離線篩選）。
    這三欄永遠是 JATOS 的值；腳本若記了同名變數，改放在 `script_<名稱>` 欄，
    對應列在 `renamed_columns`（沒有就是 {}）。
    state 非空時只匯出該 studyState 的 result（FINISHED/STARTED/DATA_RETRIEVED/ABORTED/FAIL/PRE）。
    JATOS 欄位一律隨附；失敗不 throw，回 {ok:false, error, <JATOS 欄位=null>}。

    `result_count` 是範圍內的每一筆結果，含沒有留下資料的受試者。缺資料分開回報：
    `results_without_data_file`（沒有資料檔）、`results_without_rows`（有檔但一列都沒有）、
    `component_results_without_data_file`、`unparsed_lines`（無法解析的行數）。
    另寫一份 `<檔名>.results.csv`（回應的 `results_csv`）：每筆結果一列，data_status 為
    data／no_rows／no_data_file；list_complete 為 false 表示清單可能不完整。
    主 CSV 不為沒有資料的受試者加列。

    component_id：只取該 component 的資料；不屬於這個 study 就拒絕。
    `metadata_unavailable: true` 表示封存的 metadata.json 缺失或損毀，此時沒有資料的受試者無從得知，
    state 與 component_id 也無法套用（會拒絕）。`results_not_in_metadata`：有資料但 metadata 沒列出的結果。

    `include_context=True` 時，把每個 result 的 context（瀏覽器／螢幕／開始時間／
    JATOS 版本）攤平成欄位補進它的每一列。**context 只有按過「結束」的 result 才有**，
    其缺席不是錯誤，也不得作為排除受試者的依據——那會剛好排除掉所有中途離開的人。

    `with_run_url` defaults to False: asking JATOS for a study code is not read-only (it creates a
    study link when the batch has none), so `run_url` is null and `run_url_error` says why.
    Pass True to get the participant link of the same batch."""
    import httpx
    url = _jatos_base(url)  # harden-jatos-client：尾斜線／/jatos 後綴由工具吸收
    component_id = str(component_id or "").strip()
    path_err = None
    if not str(out_csv or "").strip():
        path_err = "out_csv is required: the CSV file to write"
    else:
        out_path = Path(out_csv).resolve()
        list_path = out_path.with_name(out_path.stem + ".results.csv")
        path_err = _companion_path_error(list_path)
    if path_err:
        return {"ok": False, "error": path_err, "study_id": None, "study_uuid": None,
                "run_url": None, "jatos_gui_url": None, "run_url_error": None}

    token, _cred_err = _resolve_jatos_token(url, token)
    if _cred_err:
        return {"ok": False, "error": _cred_err, "study_id": None,
                "study_uuid": None, "run_url": None, "jatos_gui_url": None,
                "run_url_error": None}
    # batch-aware-study-links：batch_id 同時決定「取哪一批的資料」與「附哪一批的連結」。
    # 預設不取碼（run_url 為 null 並在 run_url_error 說明）：取碼會在伺服器建立 StudyLink，
    # 讀結果的工具不應有這個副作用。with_run_url=True 才取，且連結屬於同一個 batch。
    resolved = _jatos_resolve_study(url, token, study_uuid_or_id, batch_id=batch_id,
                                    with_run_url=with_run_url)
    jf = {k: resolved.get(k) for k in
          ("study_id", "study_uuid", "run_url", "jatos_gui_url", "run_url_error")}
    if not resolved.get("ok"):
        return {"ok": False, "error": resolved.get("error", "study not found"), **jf}
    try:
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/zip"}
        params, sel_err = _jatos_result_selector(
            url, token, resolved["study_id"], resolved["study_uuid"], batch_id)
        if sel_err:
            return {"ok": False, "error": sel_err, **jf}
        if component_id:
            # 不送 componentId：JATOS 對 selector 取聯集，送了不會縮小範圍，component 屬於別的 study 時
            # 還會混進那個 study 的資料。先驗歸屬，下載後再依 metadata 篩選。
            detail, detail_err = _jatos_study_detail(url, token, resolved["study_id"])
            if detail_err:
                return {"ok": False, "error": f"無法確認 component {component_id} 是否屬於這個 study"
                                              f"（{detail_err}）；未匯出。", **jf}
            known = [c.get("id") for c in detail["components"]]
            if component_id not in {str(k) for k in known}:
                return {"ok": False, "error": f"已拒絕：component {component_id} 不屬於 study "
                                              f"{resolved['study_id']}（它的 component：{known}）。", **jf}
        r = httpx.post(f"{url}/jatos/api/v1/results", headers=headers, params=params, timeout=120)
        r.raise_for_status()
        res = _records_from_results_zip(r.content, state_filter=state, include_context=include_context,
                                        component_filter=component_id)
        columns = list(dict.fromkeys([*_JATOS_RESULT_META_COLS, *(k for rec in res.records for k in rec)]))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            _write_results_csv(out_path, columns, res.records)
            _write_results_csv(list_path, _JATOS_RESULT_LIST_COLS, res.result_rows)
        except OSError as e:
            return {"ok": False, "error": f"寫檔失敗（{_jatos_exc_text(e)}）。{out_path.name} 與 "
                                          f"{list_path.name} 可能不完整或彼此不一致，請排除後重新匯出。", **jf}
        # BUG-016：壞行與零列 result 一律回報。壞行不使匯出失敗——其餘列仍值得寫出，
        # 為了一行壞掉而拒絕全部，是拿一個損失換一個更大的損失。
        return {"ok": True, **jf, "out_csv": str(out_path), "results_csv": str(list_path),
                "row_count": len(res.records), "columns": columns,
                "renamed_columns": res.renamed_columns, "result_count": len(res.result_ids),
                "unparsed_lines": res.bad_lines, "results_without_rows": res.results_without_rows,
                "results_without_data_file": res.results_without_data_file,
                "component_results_without_data_file": res.component_results_without_data_file,
                "metadata_unavailable": res.metadata_unavailable,
                "results_not_in_metadata": res.results_not_in_metadata}
    except Exception as e:
        return {"ok": False, "error": _jatos_exc_text(e), **jf}


@mcp.tool()
def export_jatos_result_files(url: str, token: str = "", study_uuid_or_id: str = "", out_dir: str = "",
                              batch_id: str = "", state: str = "") -> dict:
    """下載某 JATOS study 的結果並**原樣**解開：每筆 component result 的 data.txt 與上傳檔案，
    外加一份索引。適用任何腳本類型。

    export_jatos_results 把結果攤平成一張 CSV，前提是每列是一個 JSON 物件（OSWeb 的形狀）。
    其他函式庫可能送出 CSV、單一 JSON 文件、純文字，或以 jatos.uploadResultFile 上傳錄音、
    錄影、圖檔——本工具不解析也不轉換，原樣寫出。

    out_dir 內的結構與 JATOS 的結果封存相同：study_result_<id>/comp-result_<id>/data.txt 與
    .../files/<檔名>，另有 metadata.json（封存自帶、原樣）、index.json、index.csv。
    索引每列是一筆 component result，標明 study_result_id、worker、studyState、batch、
    **component_id／component_uuid／component_title**（多 component 的 study 靠這個分辨資料屬於哪一頁）、
    data_file、上傳檔案清單。

    out_dir 裡若有上次匯出、這次不會覆寫的結果檔，拒絕且什麼都不寫：它們會留在新索引旁邊，看起來像
    這次的結果。請改用新的資料夾。結果增加後重新匯出到同一個資料夾則可以。

    batch_id：只取該 batch（歸屬由本工具驗證，見 export_jatos_results）。state：只留該 studyState
    的結果（FINISHED 等；client-side 過濾）。唯讀：只發 GET 與取結果的 POST，不刪除、不改動伺服器。
    回傳 out_dir、index_json、index_csv、各項計數、component_results_without_content
    （metadata 有列、封存裡卻沒有任何內容的 component result；索引裡也有它的列）、
    study_results_without_content、metadata_unavailable（metadata.json 缺失或損毀，此時帶 state 會拒絕）、
    results_not_in_metadata，以及 JATOS 欄位。
    """
    import httpx
    try:
        from .results_archive import ArchiveRefused, unpack_results_archive
    except ImportError:
        from results_archive import ArchiveRefused, unpack_results_archive
    url = _jatos_base(url)
    nulls = {"study_id": None, "study_uuid": None, "run_url": None, "jatos_gui_url": None,
             "run_url_error": None}
    if not out_dir:
        return {"ok": False, "error": "out_dir is required: the directory to unpack the results into",
                **nulls}
    token, _cred_err = _resolve_jatos_token(url, token)
    if _cred_err:
        return {"ok": False, "error": _cred_err, **nulls}
    resolved = _jatos_resolve_study(url, token, study_uuid_or_id, batch_id=batch_id, with_run_url=False)
    jf = {k: resolved.get(k) for k in nulls}
    if not resolved.get("ok"):
        return {"ok": False, "error": resolved.get("error", "study not found"), **jf}
    try:
        params, sel_err = _jatos_result_selector(
            url, token, resolved["study_id"], resolved["study_uuid"], batch_id)
        if sel_err:
            return {"ok": False, "error": sel_err, **jf}
        # component 標題只是索引的輔助欄：讀不到就留空，不影響匯出
        detail, _detail_err = _jatos_study_detail(url, token, resolved["study_id"])
        titles = {c.get("id"): c.get("title") for c in (detail or {}).get("components", [])}
        r = httpx.post(f"{url}/jatos/api/v1/results",
                       headers={"Authorization": f"Bearer {token}", "Accept": "application/zip"},
                       params=params, timeout=300)
        r.raise_for_status()
        summary = unpack_results_archive(r.content, out_dir, state_filter=state,
                                         component_titles=titles)
        return {"ok": True, **jf, **summary}
    except ArchiveRefused as e:
        return {"ok": False, "error": f"results archive refused: {e}", **jf}
    except Exception as e:
        return {"ok": False, "error": _jatos_exc_text(e), **jf}


@mcp.tool()
def list_jatos_results(url: str, token: str = "", study_uuid_or_id: str = "", batch_id: str = "",
                       with_run_url: bool = False) -> dict:
    """發現某 JATOS study 有哪些結果可下載：POST /results/metadata → 彙整 result_total、
    by_state（各 studyState 計數）、worker_count、一行 summary。JATOS 欄位隨附；不 throw。

    `with_run_url` defaults to False: asking JATOS for a study code is not read-only (it creates a
    study link when the batch has none), so `run_url` is null and `run_url_error` says why.
    Pass True to get the participant link of the same batch."""
    from collections import Counter

    import httpx
    url = _jatos_base(url)  # harden-jatos-client：尾斜線／/jatos 後綴由工具吸收

    token, _cred_err = _resolve_jatos_token(url, token)
    if _cred_err:
        return {"ok": False, "error": _cred_err, "study_id": None,
                "study_uuid": None, "run_url": None, "jatos_gui_url": None,
                "run_url_error": None}
    # batch-aware-study-links：batch_id 同時決定「取哪一批的資料」與「附哪一批的連結」。
    # 預設不取碼（run_url 為 null 並在 run_url_error 說明）：取碼會在伺服器建立 StudyLink，
    # 讀結果的工具不應有這個副作用。with_run_url=True 才取，且連結屬於同一個 batch。
    resolved = _jatos_resolve_study(url, token, study_uuid_or_id, batch_id=batch_id,
                                    with_run_url=with_run_url)
    jf = {k: resolved.get(k) for k in
          ("study_id", "study_uuid", "run_url", "jatos_gui_url", "run_url_error")}
    if not resolved.get("ok"):
        return {"ok": False, "error": resolved.get("error", "study not found"), **jf}
    try:
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        params, sel_err = _jatos_result_selector(
            url, token, resolved["study_id"], resolved["study_uuid"], batch_id)
        if sel_err:
            return {"ok": False, "error": sel_err, **jf}
        r = httpx.post(f"{url}/jatos/api/v1/results/metadata", headers=headers, params=params, timeout=30)
        r.raise_for_status()
        body = r.json()
        studies = body.get("data", []) if isinstance(body, dict) else (body or [])
        study_results = studies[0].get("studyResults", []) if studies else []
        by_state = Counter(sr.get("studyState") for sr in study_results)
        workers = {sr.get("workerId") for sr in study_results}
        total = len(study_results)
        state_str = ", ".join(f"{n} {st}" for st, n in by_state.items()) or "none"
        summary = f"{total} results ({state_str}) from {len(workers)} workers"
        return {"ok": True, **jf, "result_total": total, "by_state": dict(by_state),
                "worker_count": len(workers), "summary": summary}
    except Exception as e:
        return {"ok": False, "error": _jatos_exc_text(e), **jf}


# ── Packaging and static checks (openspec: add-jatos-study-toolset, tasks 4-5) ──
# Local only: no network, no deploy gate involved.  The logic lives in check.py / build.py so
# that the CLI can share it (tasks 8.2).  Imports are inside the functions with the relative /
# absolute fallback, because the server is launched as a script (BUG-019).

@mcp.tool()
def check_jatos_study(source_dir: str) -> dict:
    """Static deployment-layer check of a JATOS study, for any script type.

    source_dir: a study source directory = one .jas file plus the study assets directory named
    by data.dirName (an unpacked .jzip; every study exported from JATOS has this shape).

    errors: what JATOS would reject or what is broken on arrival (.jas missing/duplicated/invalid,
    missing study or component uuid, duplicate component uuid, htmlFilePath missing or escaping the
    assets directory, dirName mismatch, more than one top-level directory, symlinks).
    warnings: jatos.js wiring a text scan cannot settle (component HTML without jatos.js and no
    run-time load of it, no call (via jatos, window.jatos or an alias of it)
    that submits data, no call that ends the study, absolute or http:// resources, no asset reading
    jatos_mcp_build_id). Frameworks such as OSWeb, lab.js or PsychoJS wrap jatos.* calls, so a
    warning is not a verdict; running the study belongs to the script-type toolset.
    Returns ok (true iff no errors), errors, warnings, study, components, wiring, summary.
    """
    try:
        from .check import check_jatos_study as _check
    except ImportError:
        from check import check_jatos_study as _check
    return _check(source_dir)


@mcp.tool()
def build_jatos_study(source_dir: str, out_path: str = "", adopt_from: str = "",
                      component_map: list[int | None] | None = None,
                      components: list[dict] | None = None, study_title: str = "",
                      seed_from: str = "", new_identity: bool = False) -> dict:
    """Package a study source directory into a .jzip, deterministically.

    source_dir: one .jas + the assets directory. out_path: where to write the .jzip
    (default: <source_dir>.jzip next to the source directory).

    Refuses a source that check_jatos_study reports errors for; never generates a study or
    component uuid. The only change to the content is the build identifier: 12 hex characters
    derived from the .jas and every asset, written into the study input under
    jatos_mcp_build_id (scripts read jatos.studyInput.jatos_mcp_build_id and should record it
    with each result so data from before and after an in-place update can be told apart).
    Same source -> same bytes (same sha256). Returns jzip_path, sha256, build_id, study_uuid,
    component_uuids, asset counts, warnings.

    adopt_from: a NATIVE export (.jzip or folder) from lab.js, jsPsych Builder, OSWeb, or a plain
    folder (PsychoPy, SurveyJS, hand-written). Native exporters do not keep identity (new uuids
    per export, no component uuid, studyInput null), so never import them directly over a
    running study: adopt them. The export's assets and per-component htmlFilePath/title/
    componentInput replace the source's; study uuid, component uuids, title, dirName,
    studyInput, batchList and other settings stay as in source_dir. This WRITES source_dir
    (previous files kept in <source_dir>.adopt-backup/) and only if the result has no errors.
    Components pair by position; if counts differ pass component_map (per export component:
    source index to inherit from, or null = new component). If source_dir has no .jas yet it is
    created once (from the export's .jas, filling missing uuids; or for a folder without .jas
    from components=[{"title", "html_file_path"}] or its only HTML file, titled study_title).
    seed_from: on that FIRST adoption of a study that is ALREADY on a JATOS server, the study's
    JATOS export (.jzip from export_jatos_study). The source then starts with the online study
    uuid, component uuids, study input and batches; without it the first import adds new
    components and turns the online ones inactive (seen on JATOS 3.11.2).
    An archive whose entry names start with "/" (JATOS rejects those) is adopted with the names
    taken as relative; a study or component input stored as a JSON object is rewritten as text.

    new_identity: ONLY when the source is really a DIFFERENT study than the one its uuids belong
    to (a copied source, an example used as a starting point; check_jatos_study_identity reports
    such collisions). Replaces the study uuid, every component uuid and every batch uuid in the
    source .jas with new ones (previous .jas kept in <source_dir>.identity-backup/), then
    packages. The result is a NEW study with no connection to the old one's results, links or
    batches. Without adopt_from it renews an existing source; with adopt_from it applies to the
    first adoption only; never with seed_from. Do not use it to "fix" a refused update of the
    same study.
    """
    try:
        from .build import build_jatos_study as _build
    except ImportError:
        from build import build_jatos_study as _build
    return _build(source_dir, out_path, adopt_from=adopt_from, component_map=component_map,
                  components=components, study_title=study_title, seed_from=seed_from,
                  new_identity=new_identity)


@mcp.tool()
def export_jatos_study(url: str, token: str = "", study_uuid_or_id: str = "", out_path: str = "") -> dict:
    """Download a study's JATOS export (.jzip) from the server. Read-only.

    Use it as seed_from for the first build_jatos_study(adopt_from=...) of a study that is already
    online, so the source starts with the server's study and component uuids, study input and
    batches. GET /jatos/api/v1/studies/{id}: JATOS writes a temporary archive and deletes it after
    streaming; nothing on the server changes. out_path defaults to ./jatos_study_<uuid>.jzip.
    Returns ok, study_id, study_uuid, run_url (always null here), jatos_gui_url, jzip_path, bytes.
    """
    import httpx
    url = _jatos_base(url)
    nulls = {"study_id": None, "study_uuid": None, "run_url": None, "jatos_gui_url": None}
    token, _cred_err = _resolve_jatos_token(url, token)
    if _cred_err:
        return {"ok": False, "error": _cred_err, **nulls}
    resolved = _jatos_resolve_study(url, token, study_uuid_or_id, with_run_url=False)
    jf = {k: resolved.get(k) for k in ("study_id", "study_uuid", "run_url", "jatos_gui_url")}
    if not resolved.get("ok"):
        return {"ok": False, "error": resolved.get("error", "study not found"), **jf}
    out = Path(out_path or f"jatos_study_{resolved['study_uuid']}.jzip")
    if out.suffix.lower() != ".jzip":
        return {"ok": False, "error": f"out_path must end in .jzip, got '{out.name}'", **jf}
    try:
        r = httpx.get(f"{url}/jatos/api/v1/studies/{resolved['study_id']}",
                      headers={"Authorization": f"Bearer {token}", "Accept": "application/zip"},
                      timeout=120)
        if r.status_code != 200:
            return {"ok": False, "error": _jatos_http_error(r, "study export failed"), **jf}
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(r.content)
    except Exception as e:
        return {"ok": False, "error": _jatos_exc_text(e, "study export failed"), **jf}
    return {"ok": True, **jf, "title": resolved.get("title"), "jzip_path": str(out.resolve()),
            "bytes": len(r.content),
            "summary": f"exported '{resolved.get('title')}' (id {jf['study_id']}) to {out.name}"}


@mcp.tool()
def check_jatos_study_input(url: str, token: str = "", source_dir: str = "",
                            write_back: bool = False) -> dict:
    """Compare the study input on the server with the study source's, before an import. Read-only
    on the server.

    An overwrite import REPLACES the online study input with the source's (confirmed on JATOS
    3.11.2), and researchers often edit study input in the JATOS GUI, so an online edit would be
    lost. The source owns the study input: when they differ, look at the difference and either
    keep the source (the import will overwrite the server) or pass write_back=True to copy the
    server's value into the source .jas first. The reserved jatos_mcp_build_id key is ignored;
    null, "" and {} count as empty. The study is looked up by the source's uuid; a study that is
    not on the server yet has nothing to compare (same: true, server_study_exists: false).
    Returns ok, same, source, server, only_in_source/only_on_server/changed (objects),
    written_back, plus study_id, study_uuid, run_url (null), jatos_gui_url.
    """
    import httpx
    try:
        from .study_input import diff_study_input, source_study_input, write_back as _write_back
    except ImportError:
        from study_input import diff_study_input, source_study_input, write_back as _write_back
    url = _jatos_base(url)
    nulls = {"study_id": None, "study_uuid": None, "run_url": None, "jatos_gui_url": None}
    try:
        source_value, key, src = source_study_input(source_dir)
    except Exception as e:
        return {"ok": False, "error": f"cannot read the study source: {e}", **nulls}
    study_uuid = src.data.get("uuid")
    if not study_uuid:
        return {"ok": False, "error": "the source .jas has no data.uuid", **nulls}
    token, _cred_err = _resolve_jatos_token(url, token)
    if _cred_err:
        return {"ok": False, "error": _cred_err, **nulls, "study_uuid": study_uuid}
    resolved = _jatos_resolve_study(url, token, study_uuid, with_run_url=False)
    jf = {k: resolved.get(k) for k in ("study_id", "study_uuid", "run_url", "jatos_gui_url")}
    if not resolved.get("ok"):
        if "not found" in str(resolved.get("error", "")):
            return {"ok": True, "same": True, "server_study_exists": False, "source": source_value,
                    "server": None, "written_back": False, **jf, "study_uuid": study_uuid,
                    "summary": "study not on the server yet: nothing to compare"}
        return {"ok": False, "error": resolved.get("error"), **jf}
    try:
        r = httpx.get(f"{url}/jatos/api/v1/studies/{resolved['study_id']}/properties",
                      headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                      timeout=10)
        if r.status_code != 200:
            return {"ok": False, "error": _jatos_http_error(r, "study properties"), **jf}
        server_value = (r.json().get("data") or {}).get("studyInput")
    except Exception as e:
        return {"ok": False, "error": _jatos_exc_text(e, "study properties"), **jf}
    d = diff_study_input(source_value, server_value)
    written = False
    if write_back and not d["same"]:
        _write_back(src, key, server_value)
        written = True
    summary = ("study input identical on server and source" if d["same"] else
               "study input differs" + ("; server value written into the source" if written else
                                        "; an import would overwrite the server's value"))
    return {"ok": True, "server_study_exists": True, **d, "written_back": written, **jf,
            "summary": summary}


def _jatos_result_summary(url: str, token: str, study_uuid: str) -> tuple:
    """該 study 目前有幾筆結果 → `(total, by_state, error)`；取不到回 `(None, None, 錯誤字串)`。

    覆蓋是就地更新（fix-jatos-inplace-update），結果全部保留；但筆數仍決定這是「還沒收案」
    還是「正在收案」的 study——後者被換掉腳本時，更新前已開始作答的受試者跑的是舊版，
    資料會混雜兩個版本。**0 筆與 47 筆是完全不同的決定**，所以覆蓋確認訊息與稽核都要有它。

    筆數是 advisory：**取不到絕不改變閘門判斷**（兩個方向都不得），故一律吞例外回
    `(None, None, 訊息)`，由呼叫端決定怎麼措辭。

    端點與 `list_jatos_results` 相同，但**刻意走 GET 而非 POST**（該路徑兩種方法都有）。
    覆蓋閘的拒絕路徑有一條不變式：零網路寫入，而規範與測試是以「不得發出 POST」
    作為它的代理判準。這裡要查的是筆數，用 GET 就能查——為了一個唯讀查詢去鬆綁
    那條斷言，等於用一個安全保證換一段訊息文字。
    """
    import httpx
    from collections import Counter

    try:
        r = httpx.get(
            f"{url}/jatos/api/v1/results/metadata",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            params={"studyUuid": study_uuid},
            timeout=30,
        )
        r.raise_for_status()
        body = r.json()
        studies = body.get("data", []) if isinstance(body, dict) else (body or [])
        rows = studies[0].get("studyResults", []) if studies else []
        return len(rows), dict(Counter(x.get("studyState") for x in rows)), None
    except Exception as e:
        return None, None, _jatos_exc_text(e)


def _overwrite_cost_text(total, by_state, err) -> str:
    """覆蓋確認訊息裡的結果筆數句。取不到時明說取不到，**不得暗示 0**。

    覆蓋是就地更新，結果全部保留（fix-jatos-inplace-update）；筆數仍要講，因為它決定這是
    「還沒收案的 study」還是「正在收案的 study」——後者被換掉腳本的後果完全不同。
    """
    if total is None:
        return f"⚠️ 無法取得該 study 目前的結果筆數（{err}）。就地更新不會刪除任何結果。"
    if total == 0:
        return "該 study 目前有 0 筆結果。"
    detail = "、".join(f"{n} 筆 {st}" for st, n in (by_state or {}).items())
    return (f"該 study 目前有 **{total} 筆結果**（{detail}），更新會全部保留；"
            f"但更新前已開始作答的受試者跑的是舊版腳本，資料會混雜兩個版本。")




def _jatos_study_detail(url: str, token: str, study_id) -> tuple:
    """GET /studies/{id}/properties?withComponentProperties=true → (detail, error)。唯讀、不 raise。"""
    import httpx
    try:
        r = httpx.get(f"{url}/jatos/api/v1/studies/{study_id}/properties",
                      headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                      params={"withComponentProperties": "true"}, timeout=15)
        if r.status_code >= 400:
            return None, _jatos_http_error(r, "讀取 study 設定失敗")
        body = r.json()
        data = body.get("data") if isinstance(body, dict) else None
        if not isinstance(data, dict) or not isinstance(data.get("components"), list):
            return None, "study 設定的回應格式不符預期（缺 components）"
        return data, None
    except Exception as e:
        return None, _jatos_exc_text(e, "讀取 study 設定失敗")


def _magnitude_differs(local: int, remote: int) -> bool:
    """量級差異：兩邊皆 0 否；一邊 0 另一邊非 0 是；否則比值 <0.5 或 >2。"""
    if local == 0 and remote == 0:
        return False
    if local == 0 or remote == 0:
        return True
    ratio = local / remote
    return ratio < 0.5 or ratio > 2



def _same_setting(actual, expected) -> bool:
    """讀回值與預期值是否相同；JSON 文字與物件視為可比較。"""
    import json
    if actual == expected:
        return True
    try:
        a = json.loads(actual) if isinstance(actual, str) else actual
        b = json.loads(expected) if isinstance(expected, str) else expected
        return a == b
    except (TypeError, ValueError):
        return False


# ── import_jatos_study：泛化部署（add-jatos-study-toolset tasks §6）──────────────
# 由 opensesame-mcp 的 `jatos_import_study` 泛化而來。閘門順序、fail-closed、就地更新、
# 線上設定保留、稽核全數沿用；改變的只有三件事：
#   (1) 輸入是 study 來源目錄（任何腳本類型、任意數量的 component），不是 .osexp。
#   (2) studyInput 屬於來源（design D5）：不再把線上值寫回，改為匯入前比對、有差異須明示確認。
#   (3) 來源必須是「已轉換」的（使用者裁定，2026-12-14）：原生匯出（lab.js、jsPsych Builder、
#       OSWeb…）每次匯出身分都不同，直接匯入會在伺服器上長出新的 study 或新的 component。

# 來源（.jas）不表達、由研究者在 JATOS 上維護的設定。就地更新會把它們改寫成 .jas 的值，
# 故把線上值寫進打包後的 .jas 由 JATOS 在同一次匯入中套用。studyInput 不在此列（見上 (2)）。
_JATOS_PRESERVED_STUDY_FIELDS = ("endRedirectUrl", "studyEntryMsg", "comments",
                                 "linearStudy", "allowPreview", "groupStudy")
_JATOS_PRESERVED_COMPONENT_FIELDS = ("comments", "reloadable")
_JATOS_BOOL_FIELDS = {"linearStudy", "allowPreview", "groupStudy", "reloadable"}


def _jatos_component_plan(detail: dict, source_components: list) -> dict:
    """線上 component 與來源 component 以 uuid 配對 → matched／added／deactivated。

    JATOS 就地更新時以 uuid 配對 component：來源沒有的線上 component 轉為 inactive（結果保留，
    本機 3.11.2 實測），來源多出來的新建。**被停用的 active component** 是唯一會傷到作答中
    受試者的情況——他們後續送往該 component 的資料會被拒收——所以單獨列出並要求再確認。
    """
    online = [c for c in detail.get("components", []) if isinstance(c, dict)]
    by_uuid = {c.get("uuid"): c for c in online}
    src_uuids = [c.get("uuid") for c in source_components]
    matched = [{"uuid": u, "id": by_uuid[u].get("id"), "title": sc.get("title"),
                "was_active": bool(by_uuid[u].get("active", True))}
               for u, sc in zip(src_uuids, source_components) if u in by_uuid]
    added = [{"uuid": u, "title": sc.get("title")}
             for u, sc in zip(src_uuids, source_components) if u not in by_uuid]
    deactivated = [{"uuid": c.get("uuid"), "id": c.get("id"), "title": c.get("title")}
                   for c in online if c.get("uuid") not in src_uuids and c.get("active", True)]
    return {"matched": matched, "added": added, "deactivated": deactivated,
            "online_active": sum(1 for c in online if c.get("active", True))}


def _jatos_settings_to_preserve(detail: dict, source_data: dict, plan: dict) -> dict:
    """線上值 ≠ 來源值、且線上值非 null 者，列為要帶過就地更新的設定。

    回 {"study": {欄位: 值}, "components": {component uuid: {欄位: 值}}}。
    """
    def _src(obj: dict, key: str):
        return obj.get(key, False if key in _JATOS_BOOL_FIELDS else None)

    study = {}
    for key in _JATOS_PRESERVED_STUDY_FIELDS:
        if key not in detail:
            continue
        remote = detail.get(key)
        if remote is None or remote == _src(source_data, key):
            continue
        study[key] = remote
    online = {c.get("uuid"): c for c in detail.get("components", []) if isinstance(c, dict)}
    source = {c.get("uuid"): c for c in (source_data.get("componentList") or [])}
    components = {}
    for m in plan["matched"]:
        rc, sc = online.get(m["uuid"], {}), source.get(m["uuid"], {})
        kept = {}
        for key in _JATOS_PRESERVED_COMPONENT_FIELDS:
            if key not in rc:
                continue
            remote = rc.get(key)
            if remote is None or remote == _src(sc, key):
                continue
            kept[key] = remote
        if kept:
            components[m["uuid"]] = kept
    return {"study": study, "components": components}


def _jatos_online_assets_size(url: str, token: str, study_id) -> tuple:
    """GET /studies/{id}/assets/structure?flatten=true → (總位元組數, error)。唯讀、不 raise。"""
    import httpx
    try:
        r = httpx.get(f"{url}/jatos/api/v1/studies/{study_id}/assets/structure",
                      headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                      params={"flatten": "true"}, timeout=30)
        if r.status_code >= 400:
            return None, _jatos_http_error(r, "讀取線上 assets 結構失敗")
        body = r.json()
        data = body.get("data") if isinstance(body, dict) else body
        if not isinstance(data, list):
            return None, "assets 結構的回應格式不符預期"
        return sum(int(f.get("size") or 0) for f in data
                   if isinstance(f, dict) and f.get("type", "file") == "file"), None
    except Exception as e:
        return None, _jatos_exc_text(e, "讀取線上 assets 結構失敗")


def _jatos_online_build_id(detail: dict):
    """線上 studyInput 裡的 jatos_mcp_build_id；沒有（非本工具部署或已被 GUI 清掉）回 None。"""
    try:
        from .study_source import BUILD_ID_KEY
    except ImportError:
        from study_source import BUILD_ID_KEY
    si = detail.get("studyInput")
    if isinstance(si, str):
        try:
            si = _json.loads(si) if si.strip() else None
        except ValueError:
            return None
    return si.get(BUILD_ID_KEY) if isinstance(si, dict) else None


def _jatos_content_check(url: str, token: str, study_id, detail, src, build_id: str,
                         asset_bytes: int, plan) -> dict:
    """本地來源與線上版本的比對（advisory 文字＋需再確認的量級觸發條件）。

    status：identical（build_id 相同）／different／unavailable（讀不到線上設定）。
    量級指標與腳本類型無關：標題、active component 數、assets 總大小；另加「會停用線上 active
    component」。**build_id 相同時不判斷**；線上沒有 build_id（非本工具部署）時照樣判斷，
    只是無法說「相同」。
    """
    if detail is None:
        return {"status": "unavailable", "lines": ["無法讀取線上設定，無法比對本地與線上內容。"],
                "triggers": []}
    online_bid = _jatos_online_build_id(detail)
    if online_bid and online_bid == build_id:
        return {"status": "identical",
                "lines": [f"本地與線上內容相同（build_id {build_id}）。"], "triggers": []}
    lines = [f"本地 build_id {build_id}；線上 build_id "
             f"{online_bid or '（無——非本工具部署，或 studyInput 已在 JATOS 上改過）'}。"]
    triggers = []
    local_title, remote_title = src.data.get("title"), detail.get("title")
    if local_title != remote_title:
        triggers.append(f"標題不同：本地 {local_title!r}／線上 {remote_title!r}")
    local_n = sum(1 for c in src.components if c.get("active", True))
    remote_n = plan["online_active"] if plan else 0
    lines.append(f"active component 數：本地 {local_n}／線上 {remote_n}。")
    if _magnitude_differs(local_n, remote_n):
        triggers.append(f"active component 數差異達量級：本地 {local_n}／線上 {remote_n}")
    remote_bytes, size_err = _jatos_online_assets_size(url, token, study_id)
    if remote_bytes is None:
        lines.append(f"無法取得線上 assets 大小（{size_err}），未比較大小。")
    else:
        lines.append(f"assets 總大小：本地 {asset_bytes} bytes／線上 {remote_bytes} bytes。")
        if _magnitude_differs(asset_bytes, remote_bytes):
            triggers.append(f"assets 總大小差異達量級：本地 {asset_bytes}／線上 {remote_bytes} bytes")
    if plan and plan["deactivated"]:
        listed = "、".join(f"id={c['id']} uuid={c['uuid']}" for c in plan["deactivated"])
        triggers.append(f"會停用 {len(plan['deactivated'])} 個線上 active component（{listed}）："
                        "其既有結果保留，但作答中受試者後續送往該 component 的資料會被拒收")
    return {"status": "different", "lines": lines, "triggers": triggers}


def _jatos_plan_lines(detail, detail_err, preserve: dict, plan, end_redirect_url_source) -> str:
    """覆蓋確認訊息中「將保留的線上設定」與「component 配對」兩段。"""
    lines = []
    if detail is None:
        lines.append(f"無法讀取線上設定（{detail_err}），無法列出將保留的項目。")
        return "\n".join(lines)
    kept = [f"study.{k}＝{v!r}" for k, v in preserve["study"].items()
            if not (k == "endRedirectUrl" and end_redirect_url_source == "parameter")] + \
           [f"component[{u}].{k}＝{v!r}" for u, d in preserve["components"].items() for k, v in d.items()]
    lines.append("將保留的線上設定：" + "；".join(kept) if kept else "沒有需要保留的線上設定。")
    if end_redirect_url_source == "parameter":
        lines.append(f"將預先置入 endRedirectUrl＝{preserve['study']['endRedirectUrl']!r}"
                     "（來自 end_redirect_url 參數；線上原為空白）。")
    if plan is not None:
        lines.append(f"component 配對（依 uuid）：沿用 {len(plan['matched'])} 個、"
                     f"新增 {len(plan['added'])} 個、停用 {len(plan['deactivated'])} 個。"
                     + ("沿用的 component 上，作答中受試者的後續資料不受影響。" if plan["matched"] else ""))
    return "\n".join(lines)


def _jatos_write_back_settings(url: str, token: str, study_id, mismatch: dict, ids: dict) -> dict:
    """匯入後的後備寫回（.jas 未套用的保留值）→ failed：{"study.欄位"／"component[uuid].欄位": 原值}。"""
    import httpx
    hdr = {"Authorization": f"Bearer {token}", "Accept": "application/json",
           "Content-Type": "application/json"}
    failed = {}
    targets = []
    if mismatch.get("study"):
        targets.append(("study", f"{url}/jatos/api/v1/studies/{study_id}/properties", mismatch["study"]))
    for cu, payload in (mismatch.get("components") or {}).items():
        if payload and ids.get(cu) is not None:
            targets.append((f"component[{cu}]", f"{url}/jatos/api/v1/components/{ids[cu]}", payload))
    for label, endpoint, payload in targets:
        try:
            r = httpx.patch(endpoint, headers=hdr, json=payload, timeout=30)
            ok = r.status_code < 400
        except Exception:
            ok = False
        if not ok:
            failed.update({f"{label}.{k}": v for k, v in payload.items()})
    return failed


# ── Identity against the server, and deleting what has no results ─────────────
# (openspec: add-jatos-study-toolset, design D12/D13; ruled by csc on 2026-12-15)

def _jatos_studies_list(url: str, token: str) -> tuple:
    """GET /studies/properties → (list, error)。唯讀、不 raise。"""
    import httpx
    try:
        r = httpx.get(f"{url}/jatos/api/v1/studies/properties",
                      headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                      timeout=15)
        if r.status_code >= 400:
            return None, _jatos_http_error(r, "讀取 study 清單失敗")
        data = r.json().get("data", [])
        return (data if isinstance(data, list) else []), None
    except Exception as e:
        return None, _jatos_exc_text(e, "讀取 study 清單失敗")


def _jatos_result_counts(url: str, token: str, study_uuid: str) -> tuple:
    """該 study 的結果筆數 → `(study_results, {component_id: n}, error)`；取不到回 `(None, None, 訊息)`。

    走 GET（與 `_jatos_result_summary` 同理：拒絕路徑不得發出 POST）。回應缺 `studyResults`
    陣列時視為讀不到，而不是 0 筆——刪除閘靠這個數字，寧可拒絕也不能把讀不懂當成沒有。
    """
    import httpx
    try:
        r = httpx.get(f"{url}/jatos/api/v1/results/metadata",
                      headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                      params={"studyUuid": study_uuid}, timeout=30)
        if r.status_code >= 400:
            return None, None, _jatos_http_error(r, "讀取結果筆數失敗")
        body = r.json()
        studies = body.get("data") if isinstance(body, dict) else None
        if not isinstance(studies, list):
            return None, None, "結果 metadata 的回應格式不符預期（缺 data 陣列）"
        total, per_component = 0, {}
        for st in studies:
            rows = st.get("studyResults") if isinstance(st, dict) else None
            if not isinstance(rows, list):
                return None, None, "結果 metadata 的回應格式不符預期（缺 studyResults 陣列）"
            total += len(rows)
            for row in rows:
                for cr in (row.get("componentResults") or []) if isinstance(row, dict) else []:
                    cid = cr.get("componentId") if isinstance(cr, dict) else None
                    if cid is not None:
                        per_component[cid] = per_component.get(cid, 0) + 1
        return total, per_component, None
    except Exception as e:
        return None, None, _jatos_exc_text(e, "讀取結果筆數失敗")


@mcp.tool()
def check_jatos_study_identity(url: str, token: str = "", source_dir: str = "") -> dict:
    """Read-only: compare a study source's identity (study, component and batch uuids, title,
    assets directory name) with what is on a JATOS server, BEFORE importing.

    JATOS overwrites a study with the same study uuid, refuses (403) a component uuid that
    belongs to another study, and fails with 500 (leaving an orphan assets directory on the server's
    disk) on a batch uuid that another study uses. Native exporters do the
    opposite and change uuids on every export. `combination` says which case the source is in:
    `update` (same study, in-place update), `update_title_differs` (uuid on the server under
    another title: possibly two studies sharing a uuid), `new`, or `new_same_title` (looks like
    a native re-export: adopt with seed_from). `collisions` lists component and batch uuids
    owned by another study; `advice` says what to do (e.g. build_jatos_study(new_identity=True)).

    When the study is online it also returns `online_study.locked`, `online_components` (each
    with its result count and whether it can be deleted: inactive, not in the source, no
    results) and `deployer` (a hint that the last deployment was not made by this toolset).
    Only studies the token's user is a member of are compared. Sends GET requests only and
    requests no study code. import_jatos_study runs the same comparison in its pre-flight."""
    url = _jatos_base(url)
    nulls = {"study_id": None, "study_uuid": None, "run_url": None, "jatos_gui_url": None}
    try:
        from .identity import deployer_signal, identity_report, online_component_report
        from .study_source import load_source
    except ImportError:
        from identity import deployer_signal, identity_report, online_component_report
        from study_source import load_source
    try:
        src = load_source(Path(source_dir))
        if not isinstance(src.jas, dict) or not src.data:
            return {"ok": False, "error": "the source has no readable .jas", **nulls}
    except Exception as e:
        return {"ok": False, "error": f"cannot read the study source: {e}", **nulls}
    nulls["study_uuid"] = src.data.get("uuid")
    token, _cred_err = _resolve_jatos_token(url, token)
    if _cred_err:
        return {"ok": False, "error": _cred_err, **nulls}
    studies, err = _jatos_studies_list(url, token)
    if studies is None:
        return {"ok": False, "error": err, **nulls}
    report = identity_report(src.data, studies)
    online = report["online_study"]
    out = {"ok": True, **nulls, **report,
           "online_components": None, "deployer": None, "study_results": None}
    if online is not None:
        sid = online["id"]
        out["study_id"] = sid
        out["jatos_gui_url"] = f"{url}/jatos/user#study/{sid}"
        detail, detail_err = _jatos_study_detail(url, token, sid)
        total, per_component, cnt_err = _jatos_result_counts(url, token, src.data.get("uuid"))
        out["study_results"] = total
        if detail is not None:
            out["online_study"]["locked"] = detail.get("locked", online.get("locked"))
            out["online_study"]["dirName"] = detail.get("dirName", online.get("dirName"))
            out["online_components"] = online_component_report(detail, src.components, per_component)
            out["deployer"] = deployer_signal(detail, src.components)
        errs = [e for e in (detail_err, cnt_err) if e]
        if errs:
            out["partial"] = errs
    n_col = len(report["collisions"])
    out["summary"] = (f"{report['combination']}: " + (f"{n_col} uuid collision(s) with other studies"
                                                     if n_col else "no uuid collisions")
                      + ("; online study is LOCKED" if (out["online_study"] or {}).get("locked") else ""))
    return out


def _jatos_absolute_lib_refs(assets: list) -> list:
    """Asset files (html/js) that load the JATOS library by the server-absolute path
    /assets/javascripts/jatos(.min).js.  That path is a JATOS route, not a study asset, and
    moves under jatos.urlBasePath.  Returns relative paths; unreadable files are skipped."""
    import re
    pat = re.compile(r"""["'(=\s]/assets/javascripts/jatos(?:\.min)?\.js""")
    hits = []
    for rel, path in assets:
        if rel.endswith("/") or not rel.lower().endswith((".html", ".htm", ".js", ".mjs")):
            continue
        try:
            if path.stat().st_size > 20_000_000:
                continue
            if pat.search(path.read_text("utf-8", errors="replace")):
                hits.append(rel)
        except OSError:
            continue
    return hits


_DELETE_GATE_HELP = (
    "刪除會改變外部伺服器狀態且無法復原，須由人工在啟動 MCP server 時明確設定 JATOS_ALLOW_DELETE=1 "
    "才能啟用（與 JATOS_ALLOW_DEPLOY 是兩道獨立的閘）；此為 agent 邊界閘，agent 不得自行開啟。")


def _delete_gate_open() -> bool:
    return os.environ.get("JATOS_ALLOW_DELETE", "").lower() in ("1", "true")


@mcp.tool()
def delete_jatos_study(url: str, token: str = "", study_id: int = 0, study_uuid: str = "") -> dict:
    """Delete a study from a JATOS server, ONLY if it has no results at all. Irreversible.

    Policy (csc, 2026-12-15): only a study or component WITHOUT results may be deleted. A study
    with even one study result (any state, any batch) is refused; so is one whose result count
    cannot be read, and a locked study. Never part of an update: import_jatos_study updates in
    place and never deletes.

    Needs the human-set capability gate JATOS_ALLOW_DELETE=1 (separate from JATOS_ALLOW_DEPLOY;
    an agent must not open it), and BOTH study_id and study_uuid, which must name the same
    study on the server. Deleting removes the study, its components, batches, study links and
    its assets directory. The count is read immediately before the DELETE; a participant who
    starts in between is not seen, so do not delete a study whose links are in circulation."""
    import httpx
    audit_args = {"url": url, "token": token, "study_id": study_id, "study_uuid": study_uuid}
    if not _delete_gate_open():
        _audit("delete_jatos_study", "refused-capability", audit_args)
        return _jatos_refusal("已拒絕刪除：環境變數 JATOS_ALLOW_DELETE 未設定為 1/true。" + _DELETE_GATE_HELP)
    if not study_id or not str(study_uuid or "").strip():
        return _jatos_refusal("已拒絕刪除：必須同時明示 study_id 與 study_uuid，兩者須指向伺服器上同一個 study。"
                              "未發出任何請求。")
    url = _jatos_base(url)
    token, _cred_err = _resolve_jatos_token(url, token)
    if _cred_err:
        return _jatos_refusal(f"已拒絕刪除：沒有可用的 token（{_cred_err}）。未發出任何請求。")
    studies, err = _jatos_studies_list(url, token)
    if studies is None:
        return _jatos_refusal(f"已拒絕刪除：無法確認目標 study（{err}）。未發出任何寫入請求。")
    target = next((s for s in studies if str(s.get("id")) == str(study_id)), None)
    if target is None or target.get("uuid") != study_uuid:
        _audit("delete_jatos_study", "refused-target", audit_args)
        return _jatos_refusal(
            f"已拒絕刪除：伺服器上 id={study_id} 的 study "
            + ("不存在" if target is None else f"其 uuid 是 {target.get('uuid')}，與所給的 {study_uuid} 不符")
            + "。未發出任何寫入請求。")
    title = target.get("title")
    detail, detail_err = _jatos_study_detail(url, token, study_id)
    if detail is None:
        return _jatos_refusal(f"已拒絕刪除 study id={study_id}：無法讀取其狀態（{detail_err}）。未發出任何寫入請求。",
                              study_uuid=study_uuid)
    if detail.get("locked"):
        _audit("delete_jatos_study", "refused-locked", audit_args)
        return _jatos_refusal(f"已拒絕刪除：study id={study_id}（title={title!r}）處於鎖定狀態。"
                              "鎖定是研究者設下的保護，請先由人在 JATOS 網頁上解鎖。未發出任何寫入請求。",
                              study_uuid=study_uuid)
    total, _per, cnt_err = _jatos_result_counts(url, token, study_uuid)
    if total is None:
        _audit("delete_jatos_study", "refused-unknown-results", audit_args)
        return _jatos_refusal(f"已拒絕刪除 study id={study_id}：無法讀取結果筆數（{cnt_err}），"
                              "不能確認它沒有結果。未發出任何寫入請求。", study_uuid=study_uuid)
    if total > 0:
        _audit("delete_jatos_study", "refused-has-results", {**audit_args, "result_count": total})
        return _jatos_refusal(f"已拒絕刪除：study id={study_id}（title={title!r}）有 {total} 筆結果。"
                              "依政策只刪除沒有結果的 study；有結果的請保留，或由人在 JATOS 網頁上處理。"
                              "未發出任何寫入請求。", study_uuid=study_uuid)
    try:
        r = httpx.delete(f"{url}/jatos/api/v1/studies/{study_id}",
                         headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                         timeout=60)
        if r.status_code >= 400:
            return {"ok": False, "error": _jatos_http_error(r, "delete failed"), "deleted": False,
                    "study_id": study_id, "study_uuid": study_uuid, "run_url": None,
                    "jatos_gui_url": f"{url}/jatos/user#study/{study_id}"}
    except Exception as e:
        return {"ok": False, "error": _jatos_exc_text(e, "delete failed"), "deleted": False,
                "study_id": study_id, "study_uuid": study_uuid, "run_url": None, "jatos_gui_url": None}
    _audit("delete_jatos_study", "deleted", {**audit_args, "title": title, "result_count": 0,
                                               "components": len(detail.get("components") or [])})
    after, _ = _jatos_studies_list(url, token)
    still = after is not None and any(str(s.get("id")) == str(study_id) for s in after)
    return {"ok": not still, "deleted": not still, "study_id": study_id, "study_uuid": study_uuid,
            "title": title, "run_url": None, "jatos_gui_url": None, "result_count_before": 0,
            "verified_absent": (None if after is None else not still),
            **({"error": "JATOS 回報刪除成功，但 study 仍在清單中"} if still else {})}


@mcp.tool()
def delete_jatos_component(url: str, token: str = "", study_id: int = 0, component_id: int = 0,
                           component_uuid: str = "", confirm_active: bool = False) -> dict:
    """Delete ONE component from a study on a JATOS server, ONLY if it has no results. Irreversible.

    Meant for the inactive components that earlier imports left behind (JATOS turns an online
    component that is not in the uploaded study inactive and keeps it); check_jatos_study_identity
    lists them with their result counts. A component with even one component result is refused,
    as is one whose count cannot be read, and any component of a locked study. An ACTIVE component
    additionally needs confirm_active=True, because participants may be about to run it.

    Needs the human-set gate JATOS_ALLOW_DELETE=1 and study_id, component_id and component_uuid,
    which must all agree with the server. If the component is still in your study source, the
    next import creates it again as a new component."""
    import httpx
    audit_args = {"url": url, "token": token, "study_id": study_id, "component_id": component_id,
                  "component_uuid": component_uuid}
    if not _delete_gate_open():
        _audit("delete_jatos_component", "refused-capability", audit_args)
        return _jatos_refusal("已拒絕刪除：環境變數 JATOS_ALLOW_DELETE 未設定為 1/true。" + _DELETE_GATE_HELP)
    if not study_id or not component_id or not str(component_uuid or "").strip():
        return _jatos_refusal("已拒絕刪除：必須同時明示 study_id、component_id 與 component_uuid。未發出任何請求。")
    url = _jatos_base(url)
    token, _cred_err = _resolve_jatos_token(url, token)
    if _cred_err:
        return _jatos_refusal(f"已拒絕刪除：沒有可用的 token（{_cred_err}）。未發出任何請求。")
    detail, detail_err = _jatos_study_detail(url, token, study_id)
    if detail is None:
        return _jatos_refusal(f"已拒絕刪除：無法讀取 study id={study_id}（{detail_err}）。未發出任何寫入請求。")
    study_uuid = detail.get("uuid")
    jf = {"study_id": study_id, "study_uuid": study_uuid, "run_url": None,
          "jatos_gui_url": f"{url}/jatos/user#study/{study_id}"}
    comp = next((c for c in detail.get("components") or []
                 if str(c.get("id")) == str(component_id)), None)
    if comp is None or comp.get("uuid") != component_uuid:
        _audit("delete_jatos_component", "refused-target", audit_args)
        return _jatos_refusal(
            f"已拒絕刪除：study id={study_id} "
            + (f"沒有 id={component_id} 的 component" if comp is None else
               f"的 component id={component_id} 其 uuid 是 {comp.get('uuid')}，與所給的 {component_uuid} 不符")
            + "。未發出任何寫入請求。", study_uuid=study_uuid)
    if detail.get("locked"):
        _audit("delete_jatos_component", "refused-locked", audit_args)
        return _jatos_refusal(f"已拒絕刪除：study id={study_id} 處於鎖定狀態，請先由人在 JATOS 網頁上解鎖。"
                              "未發出任何寫入請求。", study_uuid=study_uuid)
    if not study_uuid:
        return _jatos_refusal("已拒絕刪除：讀不到 study 的 uuid，無法查詢結果筆數。未發出任何寫入請求。")
    _total, per_component, cnt_err = _jatos_result_counts(url, token, study_uuid)
    if per_component is None:
        _audit("delete_jatos_component", "refused-unknown-results", audit_args)
        return _jatos_refusal(f"已拒絕刪除 component id={component_id}：無法讀取結果筆數（{cnt_err}），"
                              "不能確認它沒有結果。未發出任何寫入請求。", study_uuid=study_uuid)
    n = int(per_component.get(comp.get("id"), 0))
    if n > 0:
        _audit("delete_jatos_component", "refused-has-results", {**audit_args, "result_count": n})
        return _jatos_refusal(f"已拒絕刪除：component id={component_id}（title={comp.get('title')!r}）有 {n} 筆結果。"
                              "依政策只刪除沒有結果的 component。未發出任何寫入請求。", study_uuid=study_uuid)
    if comp.get("active", True) is not False and not confirm_active:
        _audit("delete_jatos_component", "refused-active", audit_args)
        return _jatos_refusal(f"已拒絕刪除：component id={component_id}（title={comp.get('title')!r}）目前是啟用狀態，"
                              "受試者可能正要執行它。若確定要刪，請加上 confirm_active=True。未發出任何寫入請求。",
                              study_uuid=study_uuid)
    try:
        r = httpx.delete(f"{url}/jatos/api/v1/components/{component_id}",
                         headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                         timeout=60)
        if r.status_code >= 400:
            return {"ok": False, "error": _jatos_http_error(r, "delete failed"), "deleted": False, **jf}
    except Exception as e:
        return {"ok": False, "error": _jatos_exc_text(e, "delete failed"), "deleted": False, **jf}
    _audit("delete_jatos_component", "deleted", {**audit_args, "title": comp.get("title"),
                                                   "was_active": comp.get("active", True) is not False,
                                                   "result_count": 0})
    after, _ = _jatos_study_detail(url, token, study_id)
    still = after is not None and any(str(c.get("id")) == str(component_id)
                                      for c in after.get("components") or [])
    return {"ok": not still, "deleted": not still, **jf, "component_id": component_id,
            "component_uuid": component_uuid, "title": comp.get("title"), "result_count_before": 0,
            "verified_absent": (None if after is None else not still),
            **({"error": "JATOS 回報刪除成功，但 component 仍在 study 中"} if still else {})}


_UNCONVERTED_HELP = (
    "請先轉換再匯入：以 build_jatos_study(source_dir=<長期保存的來源目錄>, adopt_from=<原生匯出>) "
    "把匯出收編進來源目錄；study 若已在伺服器上，第一次收編請加 seed_from=<export_jatos_study 的匯出>，"
    "來源才會帶著線上的 study 與 component uuid。之後以該來源目錄呼叫本工具。"
)


@mcp.tool()
def import_jatos_study(url: str, token: str = "", source_dir: str = "", jzip_dir: str = "",
                       overwrite_study_id: int = 0, confirm_content_change: bool = False,
                       confirm_study_input_change: bool = False, confirm_new_study: bool = False,
                       end_redirect_url: str = "") -> dict:
    """把 study 來源目錄打包成 .jzip 並上傳至 JATOS；study 已存在時**就地更新**，永不刪除。
    適用任何腳本類型、任意數量的 component。

    source_dir：study 來源目錄（一份 .jas＋assets 目錄），**必須是已轉換的來源**——經
    build_jatos_study／adopt 收編、身分固定的那一份。不接受 .jzip 或原生匯出檔。

    ── 閘門（依序；任一拒絕皆**零網路寫入**，只有 GET）─────────────────────────
      閘 1．部署能力：環境變數 ``JATOS_ALLOW_DEPLOY`` 須為 "1"／"true"，由人在啟動 server 時授權。
      閘 2．已轉換（無網路）：source_dir 須為目錄且 check_jatos_study 零錯誤（study 與每個
        component 都有 uuid 等）。給檔案（.jzip／.zip）一律拒絕並說明如何轉換。
      閘 3．覆蓋（pre-flight GET /jatos/api/v1/studies/properties）：
        - GET 失敗 → fail closed。
        - 查無同 uuid：全新匯入。但伺服器上已有**同標題**的 study 時拒絕，除非
          ``confirm_new_study=True``——這是未轉換的重新匯出最常見的樣子（新 uuid、同標題），
          放行會讓資料分散在兩個 study。
        - study **鎖定** → 拒絕，請先在 JATOS 網頁解鎖。
        - ``overwrite_study_id`` 未帶或不符 → 拒絕；訊息說明這次更新會改變什麼。
        - 已授權但讀不到既有 component／設定 → fail closed。
      閘 4．studyInput（已授權時）：伺服器與來源的 study input 不同且未帶
        ``confirm_study_input_change=True`` → 拒絕。就地更新會把線上 study input **整份換成來源的**；
        要保留線上的修改，先用 check_jatos_study_input(write_back=True) 寫回來源。
      閘 5．內容量級（已授權時）：build_id 不同，且下列任一成立而未帶
        ``confirm_content_change=True`` → 拒絕：標題不同、active component 數比 <0.5 或 >2、
        assets 總大小比 <0.5 或 >2、會停用線上的 active component。

    ── 就地更新做什麼（單一 ``POST /jatos/api/v1/study``，不帶 keepProperties／keepAssets）──
      **保留**：study id、受試連結與 study code、results、batches（含設定）、batch session，
        以及研究者在 JATOS 上維護、來源不表達的設定：study 的 endRedirectUrl、studyEntryMsg、
        comments、linearStudy、allowPreview、groupStudy；每個沿用 component 的 comments、reloadable。
        這些值寫進打包後的 .jas 由 JATOS 在同一次匯入中套用；匯入後讀回驗證，未生效者才以
        PATCH 後備（``write_back_patched``）；後備失敗 → ``ok: false`` 並逐項列出。
      **替換**：線上受試者正在跑的腳本與資源檔（assets 整份替換）、componentInput、
        study title／description、**studyInput**（含新的 jatos_mcp_build_id）。
      **component**：以 uuid 配對。沿用者不變；來源多出來的新建；來源沒有的轉 inactive
        （結果保留，可用原 uuid 重新匯入復活）。

    ── 作答中更新 ───────────────────────────────────────────────────
      沿用 component 時，更新前開始作答的受試者可繼續送出資料；他們跑的是已載入的舊版，資料與新版
      寫進同一個 component，須以結果中的 build_id 區分（把 jatos.studyInput.jatos_mcp_build_id
      寫進每筆結果是各腳本工具集的責任）。作答途中才去抓資源的 study 會拿到新版資源。

    ── endRedirectUrl ───────────────────────────────────────────────
      預設由人在 JATOS 網頁上自填；``end_redirect_url`` 只在線上值為空白時生效，不覆寫人填的值。

    ── 稽核（JATOS_MCP_AUDIT_LOG，token 一律遮蔽）───────────────────────────
      refused-capability；refused-unconverted；refused-overwrite（``reason`` 可能為 locked／
      same-title／study-input／content-change）；deployed；授權覆蓋另記 updated-in-place。
      讀得到來源之後的每一筆都帶 study_uuid；deployed、updated-in-place 與針對既有 study 的拒絕另帶 study_id。

    回傳 study_uuid、study_id、run_url、study_code、jatos_gui_url、build_id、components
    （matched／added／deactivated）、content_check、study_input_check、preserved_settings、
    write_back_patched、end_redirect_url_source、notices；失敗時回傳 error（仍帶 JATOS 欄位）。
    jzip_dir 為空時 .jzip 寫在來源目錄旁。
    """
    import httpx
    try:
        from .build import BuildRefused, build_source, compute_build_id
        from .check import check_source
        from .identity import deployer_signal, identity_report
        from .study_input import diff_study_input, source_study_input
        from .study_source import iter_asset_files, load_source
    except ImportError:
        from build import BuildRefused, build_source, compute_build_id
        from check import check_source
        from identity import deployer_signal, identity_report
        from study_input import diff_study_input, source_study_input
        from study_source import iter_asset_files, load_source

    audit_args = {"url": url, "token": token, "source_dir": source_dir, "jzip_dir": jzip_dir,
                  "overwrite_study_id": overwrite_study_id}

    # ── 閘 1：部署能力（先於任何副作用，含 jzip 建立）──────────────
    if os.environ.get("JATOS_ALLOW_DEPLOY", "").lower() not in ("1", "true"):
        _audit("import_jatos_study", "refused-capability", audit_args)
        return _jatos_refusal(
            "已拒絕部署：環境變數 JATOS_ALLOW_DEPLOY 未設定為 1/true。"
            "部署至 JATOS 會改變外部伺服器狀態，須由人工在啟動 MCP server 時"
            "明確設定 JATOS_ALLOW_DEPLOY=1 才能啟用；此為 agent 邊界閘，"
            "避免未經同意的自動部署。"
        )

    # ── 閘 2：已轉換（無網路）──────────────────────────────────
    source_p = Path(source_dir) if source_dir else None
    if source_p is None or not source_p.is_dir():
        _audit("import_jatos_study", "refused-unconverted", audit_args)
        what = "一個檔案（.jzip／原生匯出）" if source_p is not None and source_p.is_file() else "不存在或不是目錄"
        return _jatos_refusal(
            f"已拒絕部署：source_dir 是{what}。本工具只部署**已轉換的 study 來源目錄**"
            "（一份 .jas＋assets 目錄，身分固定）。原生匯出每次匯出的 study／component uuid 都可能不同，"
            "直接匯入會在伺服器上長出新的 study 或新的 component。" + _UNCONVERTED_HELP)
    try:
        src = load_source(source_p)
        report = check_source(src)
        if isinstance(src.data.get("uuid"), str):
            audit_args["study_uuid"] = src.data["uuid"]
    except Exception as e:
        return _jatos_refusal(f"已拒絕部署：無法讀取 study 來源目錄（{type(e).__name__}: {e}）。")
    if not report["ok"]:
        _audit("import_jatos_study", "refused-unconverted", audit_args)
        listed = "\n- ".join(f"[{e.get('code')}] {e.get('message')}" for e in report["errors"])
        # 收編的提示只在錯誤真的是缺 uuid 時才給；其他錯誤（例如 INPUT_NOT_TEXT）照訊息修正即可。
        codes = {e.get("code") for e in report["errors"]}
        if codes & {"STUDY_UUID_MISSING", "COMPONENT_UUID_MISSING"}:
            hint = "缺少 study 或 component uuid 通常代表這是未經收編的原生匯出。" + _UNCONVERTED_HELP
        else:
            hint = "請依上列訊息修正來源目錄，以 check_jatos_study 確認零錯誤後再匯入。"
        return _jatos_refusal(
            "已拒絕部署：study 來源目錄未通過 check_jatos_study，不是可部署的已轉換來源。未發出任何網路請求。\n- "
            + listed + "\n" + hint,
            study_uuid=src.data.get("uuid"))
    study_uuid = str(src.data.get("uuid"))
    # 憑證解析（csc 裁定 2026-12-15）：token 省略時與唯讀工具一樣從 JATOS_CREDENTIALS_FILE／
    # JATOS_TOKEN（限 JATOS_URL 那台）取用，token 不必進入對話。部署仍只由 JATOS_ALLOW_DEPLOY 這道人開的閘決定，
    # 且解析排在部署閘與已轉換閘之後。解析不到就拒絕，不送出空的 Bearer。
    # credential_from 記的是來源名稱（argument／file／env／none），從不記憑證本身；
    # none 表示解析失敗，稽核上要和「解析成功」分得開。
    try:
        from ._credentials import resolve_token_source
    except ImportError:
        from _credentials import resolve_token_source
    token, _cred_err, audit_args["credential_from"] = resolve_token_source(url, token)
    if _cred_err or not str(token or "").strip():
        _audit("import_jatos_study", "refused-capability", audit_args)
        return _jatos_refusal(
            "已拒絕部署：沒有可用的 token（" + str(_cred_err or "token 為空") + "）。未發出任何網路請求。",
            study_uuid=study_uuid)
    try:
        source_input, _si_key, _ = source_study_input(source_p)
        assets = iter_asset_files(src.assets_dir)
        build_id = compute_build_id(src.jas, assets)
        asset_bytes = sum(p.stat().st_size for rel, p in assets if not rel.endswith("/"))
    except Exception as e:
        return _jatos_refusal(f"已拒絕部署：無法讀取 study 來源（{type(e).__name__}: {e}）。",
                              study_uuid=study_uuid)

    jzip_dir_p = Path(jzip_dir).resolve() if jzip_dir else source_p.resolve().parent
    jzip_p = jzip_dir_p / (source_p.resolve().name + ".jzip")
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    def _resolve_id_by_uuid(target_uuid):
        """POST 回應未帶 id 時，以 uuid 回查 studies/properties 補齊（回不到則 None）。"""
        try:
            rq = httpx.get(f"{url}/jatos/api/v1/studies/properties", headers=headers, timeout=10)
            rq.raise_for_status()
            for s in rq.json().get("data", []):
                if s.get("uuid") == target_uuid:
                    return s.get("id")
        except Exception:
            return None
        return None

    def _parse_import(resp) -> tuple:
        # v1.0.1 為 top-level {id, uuid}；API 1.1.0 為 {"apiVersion", "data": {id, uuid, ...}}
        body = resp.json()
        data = body.get("data") if isinstance(body, dict) and isinstance(body.get("data"), dict) else body
        sid = data.get("id", "") if isinstance(data, dict) else ""
        uid = (data.get("uuid", "") if isinstance(data, dict) else "") or study_uuid
        if not sid:
            sid = _resolve_id_by_uuid(uid) or ""
        return sid, uid

    # 正規化置於能力閘之後、任何網路請求之前；audit_args 保留呼叫端原始輸入。
    url = _jatos_base(url)

    # ── 路徑前綴（jatos.urlBasePath）：/assets/javascripts/jatos.js 在這種伺服器上必定 404 ──
    from urllib.parse import urlparse as _urlparse
    _prefix = _urlparse(url).path.strip("/")
    if _prefix:
        _abs = _jatos_absolute_lib_refs(assets)
        if _abs:
            _audit("import_jatos_study", "refused-unconverted", {**audit_args, "reason": "url-base-path"})
            return _jatos_refusal(
                f"已拒絕匯入：目標伺服器網址帶路徑前綴（/{_prefix}），而下列檔案以伺服器絕對路徑 "
                f"/assets/javascripts/jatos.js 載入 JATOS 函式庫：{'、'.join(_abs[:10])}"
                + (f" 等 {len(_abs)} 個" if len(_abs) > 10 else "")
                + f"。在這台伺服器上該路徑實際是 /{_prefix}/assets/javascripts/jatos.js，原路徑會 404，"
                "study 無法啟動。請改成相對路徑 jatos.js（JATOS 官方建議的寫法）後重新打包。未發出任何網路請求。",
                study_uuid=study_uuid)

    # ── 閘 3：覆蓋（pre-flight 存在性檢查，fail closed）─────────────
    try:
        r_pre = httpx.get(f"{url}/jatos/api/v1/studies/properties", headers=headers, timeout=10)
        r_pre.raise_for_status()
        existing_studies = r_pre.json().get("data", [])
    except Exception as e:
        return _jatos_refusal(
            _jatos_exc_text(e, "無法確認 study 是否已存在（pre-flight GET 失敗）"),
            study_uuid=study_uuid)

    existing = next((s for s in existing_studies if s.get("uuid") == study_uuid), None)
    if existing is not None:
        audit_args["study_id"] = existing.get("id")

    # ── 身分撞號（與 check_jatos_study_identity 同一份比對）──────────
    # component uuid 屬於別的 study：JATOS 會在上傳之後回 403，這裡在上傳之前就說清楚。
    # batch uuid 與別的 study 重複：JATOS 不做事前檢查，全新匯入會撞上資料庫唯一索引 BATCH(UUID) 而回 500；
    # 交易會回復，但已搬進去的資產目錄留在伺服器磁碟上成為孤兒（JATOS 3.11.2 實測，2026-12-15）。
    # 所以這道事前拒絕是必要的，不是保險。就地更新不動線上 batch，不檢查。
    identity = identity_report(src.data, existing_studies)
    _bad = [c for c in identity["collisions"]
            if c["kind"] == "component" or (c["kind"] == "batch" and existing is None)]
    if _bad:
        _audit("import_jatos_study", "refused-overwrite", {**audit_args, "reason": "identity-collision"})
        listed = "\n- ".join(
            f"{c['kind']} uuid {c['uuid']}（{c.get('title')!r}）已屬於 "
            + "、".join(f"study id={o['id']} title={o['title']!r}" for o in c["owners"])
            for c in _bad)
        return _jatos_refusal(
            "已拒絕匯入：來源的身分與伺服器上**另一個 study** 撞號。\n- " + listed + "\n"
            "component uuid 撞號時 JATOS 會以 403 拒絕；batch uuid 撞號時 JATOS 會回 500，並在伺服器磁碟上留下孤兒資產目錄。\n"
            "若這份來源其實是另一個 study（複製來的來源、拿別人的範例當起點），請以 "
            "build_jatos_study(source_dir, new_identity=True) 換新身分後再匯入；"
            "若它就是上面那個 study，來源的 study uuid 不對，請以 seed_from 重新收編。未發出任何寫入請求。",
            study_uuid=study_uuid)

    plan = None
    detail = detail_err = None
    content = None
    si_diff = None
    preserve = {"study": {}, "components": {}}
    _n = _by_state = _cnt_err = None
    notices = []
    end_redirect_url_source = None

    if existing is None:
        title = (src.data.get("title") or "").strip().casefold()
        twins = [s for s in existing_studies
                 if title and (s.get("title") or "").strip().casefold() == title]
        if twins and not confirm_new_study:
            _audit("import_jatos_study", "refused-overwrite", {**audit_args, "reason": "same-title"})
            listed = "、".join(f"id={s.get('id')} uuid={s.get('uuid')}" for s in twins)
            return _jatos_refusal(
                f"已拒絕匯入：伺服器上沒有 uuid 為 {study_uuid} 的 study，但已有**同標題**"
                f"（{src.data.get('title')!r}）的 study：{listed}。這是未轉換的重新匯出最常見的樣子"
                "（原生工具每次匯出都換新 uuid），匯入會新建第二個 study、資料分散兩處。\n"
                "若要更新既有的那一個：" + _UNCONVERTED_HELP + "\n"
                "若確實要另建一個同標題的新 study，請加上 confirm_new_study=True 重新呼叫。未發出任何寫入請求。",
                study_uuid=study_uuid)
    else:
        existing_id = existing.get("id")
        # 以下皆為 GET：拒絕路徑的「零網路寫入」不變式不受影響。
        detail, detail_err = _jatos_study_detail(url, token, existing_id)
        if detail is not None and detail.get("locked"):
            _audit("import_jatos_study", "refused-overwrite", {**audit_args, "reason": "locked"})
            return _jatos_refusal(
                f"已拒絕更新：study id={existing_id}（title={existing.get('title')!r}）在 JATOS 上處於**鎖定**狀態，"
                "JATOS 不允許覆蓋鎖定的 study。請先在 JATOS 網頁上解鎖該 study 再重新呼叫。未發出任何寫入請求。",
                study_uuid=study_uuid)
        _n, _by_state, _cnt_err = _jatos_result_summary(url, token, study_uuid)
        if detail is not None:
            plan = _jatos_component_plan(detail, src.components)
            preserve = _jatos_settings_to_preserve(detail, src.data, plan)
            si_diff = diff_study_input(source_input, detail.get("studyInput"))
        content = _jatos_content_check(url, token, existing_id, detail, src, build_id, asset_bytes, plan)
        if identity["combination"] == "update_title_differs":
            notices.append(f"⚠️ 線上 study 的標題是 {existing.get('title')!r}，來源是 {src.data.get('title')!r}。"
                           "若這其實是兩個不同的 study 共用了同一個 uuid（複製的來源、上游範例），不要覆蓋："
                           "請以 build_jatos_study(new_identity=True) 給來源新的身分。")
        if detail is not None:
            _dep = deployer_signal(detail, src.components)
            if _dep["possibly_other_deployer"]:
                notices.append("提示：上次部署可能不是出自本工具（" + "；".join(_dep["reasons"]) + "）。"
                               "同一個 study 應只有一個部署者；原生工具的直接發佈會換掉 study input 並新增 component。")

    # ── endRedirectUrl 政策：預設由人在 JATOS 上自填；參數只填空白、不覆寫人填的值 ──
    online_url = (detail or {}).get("endRedirectUrl") if existing is not None else None
    if online_url:
        end_redirect_url_source = "online"
        if end_redirect_url and end_redirect_url != online_url:
            notices.append(f"已忽略 end_redirect_url 參數：JATOS 上已有人填的 endRedirectUrl（{online_url!r}），"
                           "依政策不覆寫。")
    elif end_redirect_url:
        preserve["study"]["endRedirectUrl"] = end_redirect_url   # 原樣傳值，不做 URL 正規化
        end_redirect_url_source = "parameter"

    if existing is not None:
        triggers = content["triggers"] if content else []
        si_differs = bool(si_diff and not si_diff["same"])
        si_line = ""
        if si_differs:
            si_line = ("\n⚠️ study input 不同：就地更新會把線上的整份換成來源的。"
                       f"只在線上：{si_diff.get('only_on_server', '（非物件）')}；"
                       f"只在來源：{si_diff.get('only_in_source', '（非物件）')}；"
                       f"值不同：{si_diff.get('changed', '（非物件）')}。"
                       "要保留線上的修改，先呼叫 check_jatos_study_input(write_back=True)；"
                       "要以來源為準，授權時加上 confirm_study_input_change=True。")
        if not (overwrite_study_id and overwrite_study_id == existing_id):
            _audit("import_jatos_study", "refused-overwrite", audit_args)
            confirm_note = ("\n⚠️ 本地與線上內容差異達量級門檻，授權時除 overwrite_study_id 外還須帶 "
                            "confirm_content_change=True：" + "；".join(triggers)) if triggers else ""
            return _jatos_refusal(
                f"已拒絕覆蓋：JATOS 上已存在 study id={existing_id}、"
                f"title={existing.get('title')!r}，其 uuid 與本地來源相同。\n"
                "覆蓋是**就地更新**：study id、受試連結、results、batches 與 batch session 都不變，"
                "但線上受試者正在跑的腳本、資源檔、componentInput 與 study input 會換成本地這份。\n"
                f"{_overwrite_cost_text(_n, _by_state, _cnt_err)}\n"
                + "\n".join(content["lines"]) + "\n"
                + _jatos_plan_lines(detail, detail_err, preserve, plan, end_redirect_url_source)
                + "".join(f"\n{n}" for n in notices)
                + si_line + confirm_note
                + f"\n若確定要更新，請以 overwrite_study_id={existing_id} 重新呼叫。",
                study_uuid=study_uuid)

        if detail is None:
            # 已授權，但讀不到既有 component 與設定：無法得知會停用哪些 component、
            # 也無法保留線上設定、無法比對 study input——fail closed。
            _audit("import_jatos_study", "refused-overwrite", audit_args)
            return _jatos_refusal(
                f"已拒絕更新 study id={existing_id}：無法讀取其 component 與線上設定（{detail_err}）。"
                "無法判斷哪些 component 會被停用——那會讓作答中受試者的後續資料被拒收，"
                "也無法保留線上設定。未發出任何寫入請求，請確認連線後重試。",
                study_uuid=study_uuid)

        if si_differs and not confirm_study_input_change:
            _audit("import_jatos_study", "refused-overwrite", {**audit_args, "reason": "study-input"})
            return _jatos_refusal(
                f"已拒絕更新 study id={existing_id}：伺服器與來源的 study input 不同。" + si_line.strip()
                + " 未發出任何寫入請求。", study_uuid=study_uuid)

        if triggers and not confirm_content_change:
            _audit("import_jatos_study", "refused-overwrite", {**audit_args, "reason": "content-change"})
            return _jatos_refusal(
                f"已拒絕更新 study id={existing_id}：本地來源與線上版本差異達量級門檻，"
                "可能不是你要更新的那一份（例如測試版蓋到正式版）。觸發條件：\n- "
                + "\n- ".join(triggers) + "\n"
                + "\n".join(content["lines"])
                + "\n確認無誤後，請加上 confirm_content_change=True 重新呼叫。未發出任何寫入請求。",
                study_uuid=study_uuid)

    # ── 打包（保留的線上設定寫進打包後的 .jas；來源檔不動）──────────────
    try:
        built = build_source(src, jzip_p, jas_overrides=preserve)
    except BuildRefused as e:
        return _jatos_refusal(f"jzip creation failed: {e}", study_uuid=study_uuid)
    except Exception as e:
        return _jatos_refusal(f"jzip creation failed: {type(e).__name__}: {e}", study_uuid=study_uuid)
    result = f"{built['jzip_path']} ({built['asset_bytes'] // 1024} KB assets)"

    def _gui(sid):
        return f"{url}/jatos/user#study/{sid}" if sid else None

    try:
        # 單數端點；**不帶** keepProperties／keepAssets——任一設 true 都會讓腳本與 componentInput
        # 版本脫節，keepProperties 還會讓新的 build_id 進不了線上 study input（實測）。
        with open(jzip_p, "rb") as f:
            r = httpx.post(f"{url}/jatos/api/v1/study", headers=headers,
                           files={"study": (jzip_p.name, f, "application/zip")}, timeout=120)
        if r.status_code >= 400:
            # JATOS 真正的原因在 body 裡。失敗時**不得**退回刪除重匯。
            fail = {"error": _jatos_http_error(r, "upload failed"), "jzip": result,
                    "ok": False, "study_id": None, "study_uuid": study_uuid,
                    "run_url": None, "study_code": None, "jatos_gui_url": None}
            if r.status_code == 403:
                # 身分比對只看得到 token 使用者是成員的 study；uuid 若屬於別人的 study，
                # 只有 JATOS 自己會擋（cortex 實測：官方範例的 uuid 已被他人使用）。
                fail["hint"] = ("JATOS 以 403 拒絕：常見原因是來源的 study 或 component uuid 已屬於伺服器上"
                                "您不是成員的 study（check_jatos_study_identity 看不到它）。若這份來源是另一個"
                                "study（例如官方範例），請以 build_jatos_study(source_dir=..., new_identity=True) "
                                "換成新身分後再匯入。")
            return fail
        study_id, study_uuid = _parse_import(r)
        audit_args.update(study_uuid=study_uuid, study_id=study_id or None)

        # 讀回驗證：保留值本應由 .jas 在匯入時套用；未生效者才以 PATCH 後備。
        preserved = {"study": dict(preserve["study"]),
                     "components": {u: dict(d) for u, d in preserve["components"].items()}}
        write_back_patched, preserve_failed = [], {}
        components_after = None
        after = None
        if study_id:
            after, _after_err = _jatos_study_detail(url, token, study_id)
            if after is not None:
                components_after = {c.get("uuid"): c for c in after.get("components", [])}
            if preserved["study"] or preserved["components"]:
                if after is None:
                    mismatch = {"study": dict(preserved["study"]),
                                "components": {u: dict(d) for u, d in preserved["components"].items()}}
                    ids = {m["uuid"]: m["id"] for m in (plan["matched"] if plan else [])}
                else:
                    ids = {u: c.get("id") for u, c in components_after.items()}
                    mismatch = {
                        "study": {k: v for k, v in preserved["study"].items()
                                  if not _same_setting(after.get(k), v)},
                        "components": {u: {k: v for k, v in d.items()
                                           if not _same_setting((components_after.get(u) or {}).get(k), v)}
                                       for u, d in preserved["components"].items()},
                    }
                    mismatch["components"] = {u: d for u, d in mismatch["components"].items() if d}
                if mismatch["study"] or mismatch["components"]:
                    preserve_failed = _jatos_write_back_settings(url, token, study_id, mismatch, ids)
                    write_back_patched = [f"study.{k}" for k in mismatch["study"]] + \
                                         [f"component[{u}].{k}" for u, d in mismatch["components"].items()
                                          for k in d]

        _audit("import_jatos_study", "deployed", {**audit_args, "build_id": build_id})
        if existing is not None:
            _audit("import_jatos_study", "updated-in-place", {
                **audit_args,
                "build_id": build_id,
                "result_count_at_update": _n if _n is not None else "unknown",
                "components_matched": [m["uuid"] for m in plan["matched"]] if plan else [],
                "components_added": [m["uuid"] for m in plan["added"]] if plan else [],
                "components_deactivated": [m["uuid"] for m in plan["deactivated"]] if plan else [],
                "study_input_replaced": bool(si_diff and not si_diff["same"]),
                "preserved_fields": [f"study.{k}" for k in preserved["study"]]
                                    + [f"component[{u}].{k}" for u, d in preserved["components"].items()
                                       for k in d],
                "write_back_patched": write_back_patched,
                "preserve_failed": sorted(preserve_failed),
            })

        if not study_id:
            # 匯入可能已成功，但工具無法證明——不得以 ok:true 出貨無身分的結果
            return {"error": ("upload may have succeeded but the study identity could not be "
                              f"resolved：POST 回應未帶 id，且以 uuid {study_uuid} 回查 "
                              "studies/properties 亦無結果。請以 list_jatos_studies 確認後，"
                              "勿逕行重新匯入。"),
                    "jzip": result, "ok": False, "study_id": None,
                    "study_uuid": study_uuid, "run_url": None, "study_code": None,
                    "jatos_gui_url": None}

        # 匯入成功後取碼是刻意保留的：部署已是人開閘後的寫入，受試連結是部署的交付物，
        # 取碼可能建立的 StudyLink 屬於這次部署的一部分（就地更新時通常早已存在）。
        # 讀取類工具才預設不取（見 _jatos_resolve_study 的 with_run_url）。
        run_url, study_code, run_url_error = _jatos_run_url(url, token, study_id)
        response = {
            "ok": not preserve_failed,
            "run_url_error": run_url_error,
            "study_uuid": study_uuid,
            "study_id": study_id,
            "study_exists": existing is not None,
            "jzip": result,
            "run_url": run_url,
            "study_code": study_code,
            "jatos_gui_url": _gui(study_id),
            "build_id": build_id,
            "components": ({k: plan[k] for k in ("matched", "added", "deactivated")} if plan else
                           {"matched": [], "deactivated": [],
                            "added": [{"uuid": c.get("uuid"), "title": c.get("title")}
                                      for c in src.components]}),
            "content_check": content["status"] if content else None,
            "study_input_check": ({k: si_diff.get(k) for k in
                                   ("same", "only_in_source", "only_on_server", "changed")}
                                  if si_diff else None),
            "preserved_settings": preserved,
            "write_back_patched": write_back_patched,
            "end_redirect_url_source": end_redirect_url_source,
            "warnings": built["warnings"],
            "notices": notices,
        }
        # 伺服器實際使用的資產目錄名稱：全新匯入時若名稱已被別的 study 使用，JATOS 會自動加後綴。
        _online_dir = (after or {}).get("dirName") if study_id else None
        response["online_dir_name"] = _online_dir
        if _online_dir and _online_dir != src.data.get("dirName"):
            response["notices"].append(
                f"伺服器上的資產目錄名稱是 {_online_dir!r}，來源是 {src.data.get('dirName')!r}。"
                "名稱已被別的 study 使用時 JATOS 會自動加後綴；就地更新會沿用線上的名稱，來源不需要修改。")
        if preserve_failed:
            listed = "；".join(f"{k}＝{v!r}" for k, v in preserve_failed.items())
            response["error"] = (
                "匯入已完成（study 已就地更新；重新匯入不會修復此問題），"
                f"但下列線上設定未能寫回，請到 JATOS 手動補回：{listed}"
            )
        return response
    except Exception as e:
        return {"error": _jatos_exc_text(e, "upload failed"), "jzip": result,
                "ok": False, "study_id": None, "study_uuid": study_uuid,
                "run_url": None, "jatos_gui_url": None}


def _covered_sources(path: str) -> list:
    """指紋涵蓋的檔案：與 `path` 同目錄的所有 `.py`，依檔名排序。

    只含 `.py`：測試與資料檔不影響 server 行為，納入只會讓指紋在無關改動上跳動。
    """
    try:
        return sorted(Path(path).parent.glob("*.py"), key=lambda p: p.name)
    except Exception:
        return []


def _source_fingerprint(path: str) -> str:
    """**整個套件**所有 `.py` 內容的 SHA-256 前 12 碼；讀不到回 `"unavailable"`。不 raise。

    取檔案**內容**而非套件 metadata：原地編輯原始碼時 metadata 不會變，而那正是
    本指紋要解決的情境（server 載著與磁碟不同的程式碼）。

    ⚠️ **涵蓋整個套件而非單一檔案**。邏輯會遷移到同套件的其他模組——`_credentials.py`
    的憑證解析、`_varscan.py` 的變數碰撞分析都不在 `server.py` 裡。只雜湊主模組時，
    改動那些檔指紋不會變，**而本資源的說明寫著「相同 ⇒ 行為差異是真的，值得查」**，
    於是它會把讀的人指向錯的方向——正是本資源要防的那種誤判，由資源自己製造。
    依檔名排序後串接，故新增模組自動納入，不必每加一個檔就記得回頭改這裡。
    """
    import hashlib

    files = _covered_sources(path)
    if not files:
        return "unavailable"
    h = hashlib.sha256()
    try:
        for f in files:
            h.update(f.name.encode("utf-8"))
            h.update(f.read_bytes())
    except Exception:
        return "unavailable"
    return h.hexdigest()[:12]


# import 當下算一次，之後不再更新——這正是重點：它記錄的是**記憶體裡這一份**，
# 與磁碟上的檔案比對才看得出 server 是不是舊的。
_BUILD_FINGERPRINT = _source_fingerprint(__file__)


@mcp.resource("server://build", mime_type="application/json")
def get_server_build_resource() -> str:
    """載入中模組的識別資訊——用來判斷「server 是不是還載著舊程式碼」。

    MCP server 啟動時載入模組並持有到重連為止。修好 bug 之後，尚未重連的 host 會
    繼續用舊程式碼回答，而**回應完全正常**：沒有錯誤、沒有警告，只是行為是修正前的。
    更難分辨的是部分更新的模組——它會產生**任何單一 commit 都不會產生的行為組合**，
    看起來非常像一個真 bug（2026-09-03 現場發生過兩次，見 PROGRESS.md）。

    用法：讀本資源取得 `fingerprint`，再對工作區的 `source_path` 重算 SHA-256 前 12 碼。
    不同 ⇒ server 是舊的，重連 host 即可；相同 ⇒ 行為差異是真的，值得查。

    `package_version` 一併附上，但**它不足以判斷**：原地編輯原始碼時版本號不會變。
    """
    import platform
    import sys

    try:
        from importlib.metadata import version as _pkg_version
        pkg = _pkg_version("jatos-mcp")
    except Exception:
        pkg = "unknown"

    return _json.dumps({
        "fingerprint": _BUILD_FINGERPRINT,
        "covered_files": [f.name for f in _covered_sources(__file__)],
        "package_version": pkg,
        "source_path": str(Path(__file__).resolve()),
        "python": platform.python_version(),
        "note": ("fingerprint 為 import 當下**套件內所有 .py**（見 covered_files，依檔名排序）"
                 "內容的 SHA-256 前 12 碼。與工作區重算的值不同，代表 server 載著舊模組，"
                 "重連 host 即可。package_version 不足以判斷（原地編輯原始碼時它不會變）；"
                 "指紋亦僅就 covered_files 所列的檔案而言——曾有一版只雜湊 server.py，"
                 "於是改動 _credentials.py 時指紋不動而本說明仍稱『相同代表行為差異是真的』。"
                 "串接規則（供外部重算）：對 covered_files 依**檔名**排序，"
                 "每個檔依序 update(檔名的 UTF-8 位元組) 再 update(檔案內容位元組)，"
                 "無分隔字元；取 SHA-256 十六進位前 12 碼。"),
    }, ensure_ascii=False)


@mcp.resource("jatos://studies", mime_type="application/json")
def get_jatos_studies_resource() -> str:
    """JATOS 研究清單（mirror of list_jatos_studies tool）。

    憑證自 JATOS_URL / JATOS_TOKEN 環境變數 —— resource URI 無法帶 url/token，
    故 session 導入式憑證走 env；缺任一時**不 raise**，改回傳 error JSON
    字串（resource 絕不應丟例外中斷 host 端讀取，見 jatos-actions-require-
    human-check：只有人工在 session 設定這兩個變數時此鏡像才可用）。
    """
    url = os.environ.get("JATOS_URL", "")
    token = os.environ.get("JATOS_TOKEN", "")
    if not url or not token:
        return _json.dumps(
            {"error": "JATOS_URL / JATOS_TOKEN 環境變數未設定；此唯讀鏡像僅在人工監督的 session 設定這兩個變數時可用"},
            ensure_ascii=False,
        )
    return _json.dumps(list_jatos_studies(url, token), ensure_ascii=False)


# ── Prompts ───────────────────────────────────────────────────


@mcp.prompt(
    name="download_jatos_data",
    description="下載 JATOS 結果資料工作流：發現可下載結果 → 匯出為 OpenSesame 格式 CSV。",
)
def download_jatos_data_prompt(
    study: str = Field(default="", description="JATOS study 的 uuid 或 id（留空則先列出所有 study）"),
) -> list[base.Message]:
    target = f"study {study!r}" if study else "目標 study（先用 list_jatos_studies 選定）"
    template = f"""你要從 JATOS 下載 {target} 的參與者結果並轉為 CSV。

請依序：

1. `get_jatos_status`（url, token）確認連線與 token 有效。
2. `list_jatos_studies`（url, token）列出所有 study，確認要下載的 study uuid/id。
3. `list_jatos_results`（url, token, study_uuid_or_id）發現「什麼可下載」：
   幾筆結果、各 studyState（FINISHED/STARTED/DATA_RETRIEVED/ABORTED/FAIL/PRE）、幾位 worker。
4. `export_jatos_results`（url, token, study_uuid_or_id, out_csv）下載 results zip → OpenSesame 格式 CSV。
   - 多受試者：每列前置 jatos_result_id / worker_id / studyState，可離線追溯與篩選。
   - 只要完成的：傳 `state="FINISHED"` 過濾。

回報：out_csv 路徑、row_count、result_count、columns 前幾欄，及 studyState 分佈（判斷是否只取 FINISHED）。
"""
    return [base.UserMessage(template)]




def main() -> None:
    """Entry point of the `jatos-mcp` command: run the MCP server on stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
