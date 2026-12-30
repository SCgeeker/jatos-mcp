# -*- coding: utf-8 -*-
# Copyright 2026 Sau-Chin Chen. Licensed under the Apache License, Version 2.0;
# see the LICENSE file in this directory. Ported from opensesame-osweb-mcp.
"""JATOS 憑證的伺服器端解析（openspec: credentials-need-not-enter-conversation）。

每個 JATOS 工具原本都把 `token` 列為必填參數，於是**要呼叫工具就得把憑證實體化進對話
脈絡**——進工具參數、進 transcript、進任何保存該 session 的地方。擋下憑證實體化的 host
因此會擋掉整個工具面，而被擋的人改走 `curl`，那條路沒有本專案任何防護。

本模組讓**唯讀**工具在 `token` 省略時自行取得憑證。`jatos_import_study` 不使用本模組：
憑證與 `JATOS_ALLOW_DEPLOY` 是兩道獨立的閘，拿掉一道要由使用者單獨裁定。

**本模組的輸出契約：憑證值只回給呼叫端用於組 header，絕不進入任何訊息字串。**
錯誤訊息可以列出來源有哪些伺服器**名稱**（名稱不是秘密，且那正是讓查詢失敗可診斷的
東西），但不得含 token 的任何片段、前綴或長度。
"""
import os
import re
from pathlib import Path

# 人維護的憑證檔格式：`- <name>` 起始一個區塊，區塊內含 `url:` 的行給 url，
# 以 JATOS token 前綴 `jap_` 開頭的行給 token。其餘行（到期註記等）一律忽略。
_BLOCK = re.compile(r"^\s*-\s+(\S+)\s*$")
_URL = re.compile(r"^\s*url\s*:\s*(\S+)\s*$", re.I)
_TOKEN = re.compile(r"^\s*(jap_\S+)\s*$")


# 同一台本機的不同寫法。**這不是理論問題**：真的憑證檔把 local 記成 `127.0.0.1`，
# 而本專案的既有指引是用 `localhost` 呼叫（memory: localhost-not-127-in-sandbox），
# 兩者一比對就查不到憑證——開箱即撞。
# 等價僅限 loopback 這個有界的類，且**只到 host，不跨 port**：不同 port 是不同伺服器。
# 刻意不做一般性的 DNS／別名解析，那是無底洞。
_LOOPBACK = {"localhost", "127.0.0.1", "::1", "[::1]"}


def _norm(url: str) -> str:
    """比對用的 URL 正規化：去尾斜線與尾端 `/jatos`，小寫，loopback host 歸一。"""
    u = (url or "").strip().rstrip("/")
    if u.lower().endswith("/jatos"):
        u = u[: -len("/jatos")].rstrip("/")
    u = u.lower()

    m = re.match(r"^(?P<scheme>[a-z]+://)(?P<host>\[[^\]]+\]|[^/:]+)(?P<rest>.*)$", u)
    if m and m.group("host") in _LOOPBACK:
        u = m.group("scheme") + "localhost" + m.group("rest")
    return u


def parse_credentials_file(path: str) -> dict:
    """憑證檔 → `{name: {"url":…, "token":…}}`。讀不到則丟例外由呼叫端轉成訊息。

    刻意**不解析到期註記**：人維護的註記會漂移（現存那份對其中一台記 30 天，
    而本專案 `CLAUDE.md` 另一處記 90 天），把它當欄位會做出一個能以同等信心把有效
    憑證報成過期、或反之的工具。過期只能由伺服器拒絕來判定。
    """
    text = Path(path).read_text(encoding="utf-8")
    out: dict = {}
    cur = None
    for line in text.splitlines():
        m = _BLOCK.match(line)
        if m:
            cur = m.group(1)
            out.setdefault(cur, {"url": "", "token": ""})
            continue
        if cur is None:
            continue
        m = _URL.match(line)
        if m:
            out[cur]["url"] = m.group(1)
            continue
        m = _TOKEN.match(line)
        if m:
            out[cur]["token"] = m.group(1)
    return {k: v for k, v in out.items() if v["token"]}


def resolve_token(url: str, token: str) -> tuple:
    """→ `(token, error)`. See `resolve_token_source`, which also names where the token came from."""
    tok, err, _source = resolve_token_source(url, token)
    return tok, err


def resolve_token_source(url: str, token: str) -> tuple:
    """→ `(token, error, source)`；source 為 argument／file／env／none（稽核用，不含憑證）。
    `error` 非 None 時呼叫端**不得發出請求**。

    順序：呼叫參數 → 憑證檔（`JATOS_CREDENTIALS_FILE`，依 `url` 比對）→ `JATOS_TOKEN`
    （只在 `url` 與 `JATOS_URL` 是同一台時）。`url` 由 agent 填，不能單憑它決定憑證送到哪裡
    （openspec: bind-env-token-to-its-server）。

    失敗原因彼此可分辨（未設定來源／來源讀不到／來源無此台／`JATOS_TOKEN` 沒有對應的
    `JATOS_URL`／與 `JATOS_URL` 不符／伺服器拒絕／連不上）。最後兩種由呼叫端在收到回應後
    判定，其餘在這裡產生——**過期只能由伺服器說**。
    """
    if token:
        return token, None, "argument"

    src = os.environ.get("JATOS_CREDENTIALS_FILE", "").strip()
    env_token = os.environ.get("JATOS_TOKEN", "").strip()
    env_url = os.environ.get("JATOS_URL", "").strip()
    env_matches = bool(env_token and env_url) and _norm(env_url) == _norm(url)
    # 不引用 JATOS_URL 的值：網址可能帶 `user:password@`，那也是憑證。
    if not env_token:
        env_note = ""
    elif not env_url:
        env_note = ("已設定 JATOS_TOKEN，但沒有設定 JATOS_URL，無法確認它屬於哪台伺服器，所以不使用。"
                    "請由使用者在啟動 MCP server 的環境補上 JATOS_URL。")
    else:
        env_note = "JATOS_TOKEN 只用於 JATOS_URL 指定的伺服器，與這次的 url 不符，所以不使用。"

    if src:
        try:
            entries = parse_credentials_file(src)
        except Exception as e:
            return None, (f"憑證來源讀不到：{src}（{type(e).__name__}）。"
                          f"請確認 JATOS_CREDENTIALS_FILE 指向的檔案存在且可讀。"), "none"
        want = _norm(url)
        for name, ent in entries.items():
            if _norm(ent["url"]) == want or name.lower() == want:
                return ent["token"], None, "file"
        if env_matches:
            return env_token, None, "env"
        names = sorted(entries) or ["（無任何條目）"]
        return None, (f"憑證來源沒有這台伺服器：{url}。"
                      f"來源 {src} 含有的伺服器：{'、'.join(names)}。"
                      f"請確認 url 是否打錯，或在來源中補上該台。{env_note}"), "none"

    if env_matches:
        return env_token, None, "env"
    if env_token:
        return None, f"沒有可用於這台伺服器的憑證：{url}。{env_note}", "none"

    return None, ("未設定憑證來源：token 參數為空，且環境變數 JATOS_CREDENTIALS_FILE "
                  "與 JATOS_TOKEN 皆未設定。請在啟動 MCP server 的環境設定前者，"
                  "或同時設定 JATOS_TOKEN 與 JATOS_URL——"
                  "這樣憑證就不必經過對話與工具參數。"), "none"
