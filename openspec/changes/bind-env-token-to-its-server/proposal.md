# bind-env-token-to-its-server — `JATOS_TOKEN` 只送給它所屬的伺服器

## Why

`token` 省略時，憑證檔依 `url` 比對，`JATOS_TOKEN` 卻不比對：憑證檔查不到該網址、或根本沒設憑證檔時，
它會被送到呼叫者給的任何網址。`url` 由 agent 填，可能打錯，也可能來自不可信的內容；
唯讀工具沒有能力閘，所以一次呼叫就足以把 token 交給別的伺服器。
（2026-12-30 laptop 安裝前審查發現；使用者同意修正。）

## What Changes

- `JATOS_TOKEN` 只在 `url` 與 `JATOS_URL` 指同一台伺服器時使用，比對規則與憑證檔相同。
- **BREAKING**：只設 `JATOS_TOKEN`、沒設 `JATOS_URL` 的環境，省略 `token` 的呼叫會被拒絕，須補設 `JATOS_URL`。
- 「沒設 `JATOS_URL`」與「與 `JATOS_URL` 不符」各有自己的錯誤訊息，都在發出請求前拒絕。

## 沒有採用的做法

「設了憑證檔就不退回 `JATOS_TOKEN`」擋不住只設 `JATOS_TOKEN` 的環境，那裡同樣會送到任何網址。

## Impact

- 程式：`_credentials.py`；`server.py` 與 `cli.py` 只改說明文字。
- 文件：中英文 README 與手冊、`server.json`（補上 `JATOS_URL`）。
- 規範：`mcp-interface` 新增 1 條、修改 1 條。
- 出處：移植自 fork `SCgeeker/JATOS-MCP-dev` 的 PR #10（`209d663e`）。
- 不影響：明示傳入的 `token`、憑證檔查得到的伺服器、`jatos://studies`（本來就同時需要兩個變數）。
