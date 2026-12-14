# jatos-mcp — JATOS 的 AI client 工具集（MCP／CLI）

> **狀態：唯讀的 JATOS client 已搬入（連線、study 清單、受試連結、batch 唯讀、結果匯出）。**
> 打包、檢查、部署尚未實作。進度見
> [`openspec/changes/add-jatos-study-toolset/tasks.md`](openspec/changes/add-jatos-study-toolset/tasks.md)。
> 授權：Apache-2.0（見本目錄 `LICENSE`）。

```bash
cd jatos-mcp
uv sync
uv run pytest
uv run python src/jatos_mcp/server.py   # 啟動 MCP server（stdio）
```

結果匯出測試預設跑合成封存。要以真實 JATOS results zip 本機驗證，把檔案放在 repo **之外**再指定路徑
（多個檔以 `;`（Windows）或 `:` 分隔）；本 fork 公開，真實受試者資料不得提交：

```powershell
$env:JATOS_MCP_RESULTS_ZIP = "D:\data\jatos_results_a.zip;D:\data\jatos_results_b.zip"
uv run pytest tests/test_jatos_results_export.py
```

本目錄存放在 JATOS 原始碼 fork 的 `claude/project-thread-p6nmbp` 分支上，
與 JATOS 本體（Scala／Java，sbt 建置）**互不相依**：不進 `build.sbt`、不改 `app/`、`modules/`、`conf/`。
fork 內的 `jatos-api.yaml` 與 `modules/gui/conf/gui.routes` 是本工具集查證端點的權威依據。

## 它做什麼

對**任何**能在 JATOS 上執行的 study（一份以上載入 `jatos.js` 的 HTML component ＋ assets），提供四件事：

| 能力 | 說明 |
|---|---|
| 打包 | study 來源目錄 → `.jzip` |
| 檢查 | 上線前的靜態檢查（manifest、檔案、`jatos.js` 接線） |
| 部署 | 匯入 JATOS；既有 study 就地更新；受人控管的部署閘 |
| 取回資料 | 結果探索、結果資料與上傳檔案的匯出 |

## 它不做什麼

- **不產生腳本、不測試腳本的任務邏輯。** 各種腳本（OpenSesame/OSWeb、jsPsych、SurveyJS、遊戲…）的
  生成與測試由**各自的工具集**負責，例如 [`opensesame-osweb-mcp`](https://github.com/SCgeeker/opensesame-osweb-mcp)。
  那些工具集的產出是一個 study 來源目錄，交給本工具集部署。
- **不提供 batch／session 寫入工具**（沿用 `opensesame-osweb-mcp` 的政策；是選擇不做，不是做不到）。
- **不修改 JATOS 本體。**

## 文件

- [`openspec/project.md`](openspec/project.md) — 專案脈絡、版本目標、與其他工具集的分工
- [`openspec/changes/add-jatos-study-toolset/proposal.md`](openspec/changes/add-jatos-study-toolset/proposal.md) — 為什麼、改什麼、待裁定事項
- [`openspec/changes/add-jatos-study-toolset/design.md`](openspec/changes/add-jatos-study-toolset/design.md) — 設計決定與理由
- [`openspec/changes/add-jatos-study-toolset/tasks.md`](openspec/changes/add-jatos-study-toolset/tasks.md) — 任務清單
- [`openspec/changes/add-jatos-study-toolset/specs/jatos-study/spec.md`](openspec/changes/add-jatos-study-toolset/specs/jatos-study/spec.md) — 規範 delta
