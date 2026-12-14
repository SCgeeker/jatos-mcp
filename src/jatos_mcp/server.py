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

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.prompts import base
from pydantic import Field

mcp = FastMCP("jatos-mcp")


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
    """列出 JATOS 上所有 study 的 id、uuid、title。"""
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
            {"id": s.get("id"), "uuid": s.get("uuid"), "title": s.get("title")}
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

    只給**唯讀**工具用。`jatos_import_study` 刻意不呼叫本函式：憑證與
    `JATOS_ALLOW_DEPLOY` 是兩道獨立的閘，拿掉一道等於讓環境變數獨扛，
    那要由使用者單獨裁定（openspec: credentials-need-not-enter-conversation）。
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

    batch 不可經 REST **建立**（v1.0.1 無此端點），但可以**讀取**——這兩件事在既有規範裡
    曾被混為一談，導致三處 `/studies/properties` 呼叫都不帶查詢參數，整個 batch 維度看不見。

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
        })
    return out, None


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

    token 可省略：與其他唯讀工具一樣由 `JATOS_CREDENTIALS_FILE`／`JATOS_TOKEN` 解析。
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

    唯讀：只發 GET，不建立、不啟用、不停用任何東西（v1.0.1 也沒有 batch 建立端點，
    那是 GUI 工作）。`is_default` 標記 `Study.batchList[0]`，即取碼時省略 batchId 的落點。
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


# ── add-jatos-results-export：JATOS results 下載轉 CSV ＋ 發現工具 ＋ prompt ──────────
# 端點與 zip 結構經 JATOS_docs（Results-Archive-ZIP schema）＋本機 v1.0.1 實測確認：
#   POST /jatos/api/v1/results（Accept zip）→ 含 study_result_<x>/comp[-_]result_<y>/data.txt
#   ＋ root metadata.json（studyResults[].{id, studyState, workerId}）。資料 CSV 為 OpenSesame
#   風格攤平（JATOS 本身不輸出 data CSV，只有 zip/plain-text）；state 過濾為 client-side（端點
#   參數只有 result selector，無 state）。studyState 六態：PRE/STARTED/DATA_RETRIEVED/FINISHED/
#   ABORTED/FAIL。資料夾命名跨版本差異（comp-result hyphen 本機 vs comp_result underscore docs）
#   →只以 study_result_<id> 抓 result id、`*/data.txt` 泛匹配，不硬編 component 資料夾格式。

_JATOS_RESULT_META_COLS = ("jatos_result_id", "worker_id", "studyState")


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
            run_url_error = ("本工具刻意不取 study code：取碼並非唯讀動作"
                             "（JATOS 在該 batch／型態尚無 StudyLink 時會建立一筆），"
                             "發現工具不應在伺服器留下資料列。"
                             "需要受試連結請用 get_jatos_study_url（可帶 batch_id 與 worker_type）。")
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


def _records_from_results_zip(zip_bytes: bytes, state_filter: str = "",
                             include_context: bool = True) -> tuple:
    """results zip → `(records, result_ids, bad_lines, empty_result_ids)`。

    每列前置 jatos_result_id/worker_id/studyState（自 zip 內 root metadata.json 依
    study_result_<id> join）。state_filter 非空時只收該 state 的 result。資料夾容忍
    comp-result（hyphen）與 comp_result（underscore）（JATOS 版本差異）。

    `empty_result_ids` 列出「出現在封存裡卻一列都沒進來」的 result（BUG-016）：
    舊碼把這種 result 照常算進 `result_ids`，於是呼叫端看到 `result_count: 4`、
    `row_count: 354`、`ok: true`——**摘要主動聲稱那些資料在裡面**。回報一筆卻一列
    都沒有，比乾脆省略它更糟。

    `include_context`：把該 result 的 context 攤平後補進它的每一列（預設開）。
    會加寬 header，故留給呼叫端關閉。
    """
    import io as _io
    import json as _j
    import re as _re2
    import zipfile as _zip

    zf = _zip.ZipFile(_io.BytesIO(zip_bytes))
    meta_map: dict = {}
    try:
        meta = _j.loads(zf.read("metadata.json").decode("utf-8", "replace"))
        studies = meta.get("data", []) if isinstance(meta, dict) else (meta or [])
        for s in studies if isinstance(studies, list) else []:
            for sr in s.get("studyResults", []):
                meta_map[int(sr.get("id"))] = (sr.get("workerId"), sr.get("studyState"))
    except Exception:
        meta_map = {}
    records: list = []
    result_ids: list = []
    bad_lines = 0
    rows_per_rid: dict = {}
    for name in sorted(n for n in zf.namelist() if n.endswith("data.txt")):
        m = _re2.search(r"study_result_(\d+)", name)
        if not m:
            continue
        rid = int(m.group(1))
        worker_id, state = meta_map.get(rid, (None, None))
        if state_filter and state != state_filter:
            continue
        if rid not in result_ids:
            result_ids.append(rid)
        rows, ctx, bad = _parse_data_txt(zf.read(name).decode("utf-8", "replace"))
        bad_lines += bad
        flat_ctx = _flatten_context(ctx) if (include_context and ctx) else {}
        rows_per_rid[rid] = rows_per_rid.get(rid, 0) + len(rows)
        for rec in rows:
            merged = {"jatos_result_id": rid, "worker_id": worker_id, "studyState": state}
            merged.update(flat_ctx)
            merged.update(rec)
            records.append(merged)
    empty_result_ids = [r for r in result_ids if not rows_per_rid.get(r)]
    return records, result_ids, bad_lines, empty_result_ids


@mcp.tool()
def export_jatos_results(url: str, token: str = "", study_uuid_or_id: str = "", out_csv: str = "",
                         batch_id: str = "", component_id: str = "", state: str = "",
                         include_context: bool = True) -> dict:
    """下載某 JATOS study 的 results zip → 攤平為 OpenSesame 風格 CSV（UTF-8、逗號、全欄雙引號、
    header 首列、每 trial 一列、欄位＝metadata 三欄＋所有記錄變數的聯集；異質列缺欄留空）。

    metadata 三欄置前：jatos_result_id / worker_id / studyState（多受試者可追溯、離線篩選）。
    state 非空時只匯出該 studyState 的 result（FINISHED/STARTED/DATA_RETRIEVED/ABORTED/FAIL/PRE）。
    JATOS 欄位一律隨附；失敗不 throw，回 {ok:false, error, <JATOS 欄位=null>}。

    回應另帶 `unparsed_lines`（剝殼後仍無法解析的行數）與 `results_without_rows`
    （出現在封存裡卻一列都沒進來的 result id）——BUG-016 之所以活了那麼久，正是因為
    解析失敗完全無聲：沒有例外、沒有警告、`row_count` 是個看起來正常的數字。

    `include_context=True` 時，把每個 result 的 context（瀏覽器／螢幕／開始時間／
    JATOS 版本）攤平成欄位補進它的每一列。**context 只有按過「結束」的 result 才有**，
    其缺席不是錯誤，也不得作為排除受試者的依據——那會剛好排除掉所有中途離開的人。"""
    import csv as _csv
    import httpx
    url = _jatos_base(url)  # harden-jatos-client：尾斜線／/jatos 後綴由工具吸收

    token, _cred_err = _resolve_jatos_token(url, token)
    if _cred_err:
        return {"ok": False, "error": _cred_err, "study_id": None,
                "study_uuid": None, "run_url": None, "jatos_gui_url": None,
                "run_url_error": None}
    # batch-aware-study-links：batch_id 同時決定「取哪一批的資料」與「附哪一批的連結」
    resolved = _jatos_resolve_study(url, token, study_uuid_or_id, batch_id=batch_id)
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
            params["componentId"] = component_id
        r = httpx.post(f"{url}/jatos/api/v1/results", headers=headers, params=params, timeout=120)
        r.raise_for_status()
        records, result_ids, bad_lines, empty_ids = _records_from_results_zip(
            r.content, state_filter=state, include_context=include_context)
        columns = list(_JATOS_RESULT_META_COLS)
        seen = set(columns)
        for rec in records:
            for k in rec:
                if k not in seen:
                    seen.add(k)
                    columns.append(k)
        out_path = str(Path(out_csv).resolve())
        with open(out_path, "w", encoding="utf-8", newline="") as f:
            w = _csv.DictWriter(f, fieldnames=columns, extrasaction="ignore",
                                restval="", quoting=_csv.QUOTE_ALL)
            w.writeheader()
            for rec in records:
                w.writerow(rec)
        # BUG-016：壞行與零列 result 一律回報。壞行不使匯出失敗——其餘列仍值得寫出，
        # 為了一行壞掉而拒絕全部，是拿一個損失換一個更大的損失。
        return {"ok": True, **jf, "out_csv": out_path, "row_count": len(records),
                "columns": columns, "result_count": len(result_ids),
                "unparsed_lines": bad_lines, "results_without_rows": empty_ids}
    except Exception as e:
        return {"ok": False, "error": _jatos_exc_text(e), **jf}


@mcp.tool()
def list_jatos_results(url: str, token: str = "", study_uuid_or_id: str = "", batch_id: str = "") -> dict:
    """發現某 JATOS study 有哪些結果可下載：POST /results/metadata → 彙整 result_total、
    by_state（各 studyState 計數）、worker_count、一行 summary。JATOS 欄位隨附；不 throw。"""
    from collections import Counter

    import httpx
    url = _jatos_base(url)  # harden-jatos-client：尾斜線／/jatos 後綴由工具吸收

    token, _cred_err = _resolve_jatos_token(url, token)
    if _cred_err:
        return {"ok": False, "error": _cred_err, "study_id": None,
                "study_uuid": None, "run_url": None, "jatos_gui_url": None,
                "run_url_error": None}
    # batch-aware-study-links：batch_id 同時決定「取哪一批的資料」與「附哪一批的連結」
    resolved = _jatos_resolve_study(url, token, study_uuid_or_id, batch_id=batch_id)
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
                      seed_from: str = "") -> dict:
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
    """
    try:
        from .build import build_jatos_study as _build
    except ImportError:
        from build import build_jatos_study as _build
    return _build(source_dir, out_path, adopt_from=adopt_from, component_map=component_map,
                  components=components, study_title=study_title, seed_from=seed_from)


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




if __name__ == "__main__":
    mcp.run()
