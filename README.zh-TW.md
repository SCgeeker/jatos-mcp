# jatos-mcp — JATOS 的 AI client 工具集（MCP／CLI）

[English](README.md)

jatos-mcp 讓 AI 用戶端（Claude 或其他 MCP 用戶端）把 study 打包、檢查、部署到 [JATOS](https://www.jatos.org/) 伺服器，
並取回結果。凡是 JATOS 能執行的 study 都適用：OSWeb、lab.js、jsPsych、PsychoPy、SurveyJS、遊戲或手寫 HTML。

> **狀態：打包、檢查、部署、取回資料四項都已實作，測試全數通過。**
> 已在本機 JATOS 3.11.2 與 3.11.3 上驗收（見
> [`openspec/changes/archive/2026-12-30-add-jatos-study-toolset/tasks.md`](openspec/changes/archive/2026-12-30-add-jatos-study-toolset/tasks.md)）。
> 讀取 study 與 batch 屬性（`get_jatos_study_properties`）另在兩台公開的 JATOS 伺服器上做過唯讀實測（見
> [`openspec/changes/archive/2026-12-30-add-jatos-properties-read/tasks.md`](openspec/changes/archive/2026-12-30-add-jatos-properties-read/tasks.md)）。
> 授權：Apache-2.0（見 `LICENSE`）。

## 安裝

需要 Python 3.10 以上與 [uv](https://docs.astral.sh/uv/)。版本從本 GitHub repo 發佈（不在 PyPI）：

```bash
uv tool install git+https://github.com/SCgeeker/jatos-mcp   # 安裝 jatos-mcp 與 jatos-cli 兩個指令
jatos-cli --help                                            # 命令列（不含部署與刪除）
uv tool upgrade jatos-mcp                                   # 日後更新
```

`uv tool dir --bin` 會顯示兩個指令所在的資料夾；從桌面啟動的 MCP 用戶端可能需要完整路徑。

### 請本機的 AI agent 代為安裝

把下面這段 prompt 貼給能在您電腦上執行指令的 AI agent（Claude Code，或有 shell 的 Claude Desktop 等）。
它會安裝套件、把 server 註冊到您的 MCP 用戶端並確認連線，過程中不會經手您的 token。

```text
請從 https://github.com/SCgeeker/jatos-mcp 在這台電腦上安裝 jatos-mcp MCP server，
並接到我使用的 MCP 用戶端。依下列步驟進行，每一步都回報結果。

1. 確認已安裝 uv（`uv --version`）。沒有的話，用官方安裝程式安裝
   （https://docs.astral.sh/uv/getting-started/installation/），再開一個新的 shell。
2. 從 GitHub 安裝套件：
   `uv tool install git+https://github.com/SCgeeker/jatos-mcp`
3. 用 `uv tool dir --bin` 找出指令安裝的資料夾，確認 `<該資料夾>/jatos-cli --help` 能執行。
   下面的 <指令> 請用 `<該資料夾>/jatos-mcp` 的完整路徑（Windows 是 `jatos-mcp.exe`），
   因為桌面 app 不一定看得到 shell 的 PATH。
4. 先問我用哪一個 MCP 用戶端，再註冊這個 server：
   - Claude Code：`claude mcp add jatos --scope user -e JATOS_CREDENTIALS_FILE=<檔案> -- <指令>`
   - Claude Desktop 或其他用戶端：在設定檔的 "mcpServers" 下加入
     "jatos": {"command": "<指令>", "args": [], "env": {"JATOS_CREDENTIALS_FILE": "<檔案>"}}
5. <檔案> 請問我 JATOS 憑證檔的路徑。我沒有的話，在 ~/.jatos-mcp/tokens.txt 建一個範本，
   格式如下，token 由我自己填：
       - lab
         url: https://my-jatos-server.example.org
         jap_PASTE_YOUR_TOKEN_HERE
   不要叫我把 token 貼進對話，也不要顯示、複製或記錄任何 token。
6. 不要設定 JATOS_ALLOW_DEPLOY 或 JATOS_ALLOW_DELETE。這兩道閘由我自己開。
7. 請我重新啟動 MCP 用戶端。重啟後呼叫工具 get_jatos_status，帶入我的伺服器網址，
   回報 API 版本與看得到的 study 數。

日後更新：`uv tool upgrade jatos-mcp`。
```

### 從原始碼

```bash
git clone https://github.com/SCgeeker/jatos-mcp.git
cd jatos-mcp
uv sync
uv run pytest                      # 可略過
uv run jatos-mcp                   # MCP server（stdio）
uv run jatos-cli --help            # 命令列（不含部署與刪除）
```

`python src/jatos_mcp/server.py` 與 `python src/jatos_mcp/cli.py` 也能執行，供以腳本方式啟動 server 的既有設定使用。

### MCP 用戶端設定

從原始碼執行時，改用 `"command": "uv", "args": ["run", "--directory", "/path/to/jatos-mcp", "jatos-mcp"]`。

```json
{
  "mcpServers": {
    "jatos": {
      "command": "/full/path/to/jatos-mcp",
      "env": { "JATOS_CREDENTIALS_FILE": "/path/to/jatos_tokens.txt" }
    }
  }
}
```

## 工具

| MCP 工具 | 作用 | 會改動伺服器 |
|---|---|---|
| `check_jatos_study`、`build_jatos_study` | 靜態檢查；打包（可收編原生匯出） | 否 |
| `import_jatos_study` | 部署：全新匯入或就地更新 | **是**（須人開 `JATOS_ALLOW_DEPLOY`） |
| `check_jatos_study_input`、`check_jatos_study_identity`、`export_jatos_study` | 匯入前比對 study input；比對身分（uuid 撞號、同名、鎖定、遺留的 component）；下載 study 的 JATOS 匯出 | 否 |
| `delete_jatos_study`、`delete_jatos_component` | 刪除**沒有結果**的 study 或 component | **是**（須人開 `JATOS_ALLOW_DELETE`，與部署閘各自獨立） |
| `get_jatos_status`、`list_jatos_studies`、`get_jatos_study_url`、`list_jatos_batches` | 連線、清單、受試連結、batch（含屬性） | 否 |
| `get_jatos_study_properties` | 讀取 study 的完整屬性、各 component 與 batch（成員只給人數） | 否 |
| `list_jatos_results`、`export_jatos_results`、`export_jatos_result_files` | 結果探索；攤平成 CSV；原樣取回資料與上傳檔案 | 否 |

`export_jatos_results` 另寫一份 `<檔名>.results.csv`：每筆結果一列，含沒有留下資料的受試者（`data_status` 為 `data`、`no_rows` 或
`no_data_file`）。計算招募與流失請用這一份；主 CSV 只有 trial 列。
`jatos_result_id`、`worker_id`、`studyState` 三欄永遠是 JATOS 的值；腳本若有同名變數，會保留在 `script_<名稱>` 欄，並列在 `renamed_columns`。

`export_jatos_result_files` 的資料夾裡若有上次匯出、這次不會覆寫的結果檔，會拒絕匯出。每種篩選條件請用一個新資料夾。

部署只接受**已轉換的 study 來源目錄**：原生匯出（lab.js、jsPsych Builder、OSWeb…）請先用
`build_jatos_study(adopt_from=…)` 收編，否則會被拒絕。命令列沒有部署與刪除指令，是刻意的（design D6）。

來源的 uuid 若與伺服器上**另一個** study 撞號（複製來的來源、拿範例當起點），匯入會在上傳前被拒絕；
以 `build_jatos_study(new_identity=True)` 給來源新的身分。刪除只限沒有結果的對象，有一筆結果就拒絕（design D12、D13）。

本工具集是獨立的 Python 套件，與 JATOS 本體互不相依、不修改 JATOS。查證端點的權威依據是 JATOS 對應版本的
[`jatos-api.yaml`](https://github.com/JATOS/JATOS/blob/v3.11.3/jatos-api.yaml) 與
[`modules/gui/conf/gui.routes`](https://github.com/JATOS/JATOS/blob/v3.11.3/modules/gui/conf/gui.routes)（後者才有參數名、可選性與預設值）。
本工具集最初在 JATOS 原始碼的 fork 中開發，開發紀錄見 `openspec/changes/archive/2026-12-30-add-jatos-study-toolset/`。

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
  生成與測試由**各自的工具集**負責，例如 OpenSesame 的 `opensesame-osweb-mcp`（開發中，目前用於個人研究）。
  那些工具集的產出是一個 study 來源目錄，交給本工具集部署。
- **不提供 batch／session 寫入工具**（沿用 `opensesame-osweb-mcp` 的政策；是選擇不做，不是做不到）。
- **不修改 JATOS 本體。**

## 設定

| 環境變數 | 意義 |
|---|---|
| `JATOS_CREDENTIALS_FILE` | 伺服器區塊檔（`- 名稱`、`url: …`、一行 `jap_…` token）；token 依網址比對，不會進入對話 |
| `JATOS_TOKEN` | 備用 token；只送給 `JATOS_URL` 指定的伺服器，所以兩者要一起設 |
| `JATOS_ALLOW_DEPLOY` | 設為 `1` 或 `true` 才能使用 `import_jatos_study`；由人設定，agent 不得設定 |
| `JATOS_ALLOW_DELETE` | 設為 `1` 或 `true` 才能使用刪除工具；與部署閘各自獨立 |
| `JATOS_MCP_AUDIT_LOG` | 稽核紀錄路徑（JSON Lines），預設 `~/.jatos-mcp/audit.jsonl`；不寫入 token |
| `JATOS_URL` | `JATOS_TOKEN` 所屬的伺服器；也是 `jatos://studies` resource 使用的伺服器 |

環境變數在 MCP server 啟動時讀取。改了使用者層級的環境變數之後，要重新啟動 MCP 用戶端，只重連 server 無效。

## 已知限制

- **就地更新前已開始作答的受試者會繼續跑舊版**，資料寫進同一個 component。請在每筆結果記錄
  `jatos.studyInput.jatos_mcp_build_id` 以區分版本。

- **帶網址路徑前綴的 JATOS（`jatos.urlBasePath`）**：以絕對路徑 `/assets/javascripts/jatos.js` 載入函式庫的 study
  在這類伺服器上載不到函式庫（實測回 404），`import_jatos_study` 會在發出任何請求之前拒絕，請改用相對路徑
  `jatos.js`。匯入、作答、取回結果與就地更新已在帶 `/lab/` 前綴的 JATOS 3.11.3 上實測。
- **放在 assets 子資料夾裡的 component 頁面仍要寫 `jatos.js`**，不要寫 `../jatos.js`：JATOS 把每個 component 都放在
  `/publix/<study result>/<component uuid>/start` 提供，往上一層會回 404。`check_jatos_study` 會對這種寫法提出警告（`JATOS_JS_PARENT_PATH`）。
- 身分檢查只看得到 token 使用者是成員的 study。來源的 uuid 若屬於您不是成員的 study，JATOS 本身會以 HTTP 403 拒絕匯入；這時結果會帶 `hint`，指向 `build_jatos_study(new_identity=True)`。
- **不直接編輯 study 與 batch 屬性。** batch 屬性（worker type、人數上限、batchInput 等）依政策唯讀（design D7）；study 的六項線上設定（`endRedirectUrl`、`studyEntryMsg`、comments、linearStudy、allowPreview、groupStudy）在匯入時保留，其他 study 屬性只能經由來源 `.jas` 匯入改變。這些屬性可用 `get_jatos_study_properties` 與 `list_jatos_batches` 讀取；修改請在 JATOS 網頁上進行。JATOS REST API 1.1.0 其實提供 PATCH 端點（`/studies/{id}/properties`、`/batches/{id}`），這是 jatos-mcp 自己的設計選擇，不是 JATOS 的限制。
- 已驗證的 JATOS 版本是 3.11.2（完整驗收）與 3.11.3（前綴測試與屬性讀取），REST API 皆為 1.1.0；屬性讀取另在兩台公開的 JATOS 伺服器（REST API 1.1.0）上確認。

## 文件

各文件都有中英兩版；英文版從 [README.md](README.md) 連結。openspec 目錄裡的規格原文以中文（規範 delta 為英文）為準，譯本放在 `docs/`。

- [`docs/manual.zh-TW.md`](docs/manual.zh-TW.md) — 使用手冊：安裝、憑證、部署與刪除閘、常見工作流程、工具參考、疑難排解
- [`openspec/project.md`](openspec/project.md) — 專案脈絡、版本目標、與其他工具集的分工
- [`openspec/changes/archive/2026-12-30-add-jatos-study-toolset/proposal.md`](openspec/changes/archive/2026-12-30-add-jatos-study-toolset/proposal.md) — 為什麼、改什麼、待裁定事項
- [`openspec/changes/archive/2026-12-30-add-jatos-study-toolset/design.md`](openspec/changes/archive/2026-12-30-add-jatos-study-toolset/design.md) — 設計決定與理由
- [`openspec/changes/archive/2026-12-30-add-jatos-study-toolset/tasks.md`](openspec/changes/archive/2026-12-30-add-jatos-study-toolset/tasks.md) — 任務清單
- [`docs/zh-TW/spec-jatos-study.md`](docs/zh-TW/spec-jatos-study.md) — 規範 delta（`jatos-study`）中文譯本；原文為 [`spec.md`](openspec/changes/archive/2026-12-30-add-jatos-study-toolset/specs/jatos-study/spec.md)

- [`openspec/specs/`](openspec/specs/) — 現行正式規範（`jatos-study`、`mcp-interface`，英文）；已完成的 change 在 `openspec/changes/archive/`

讀取 study 與 batch 屬性（change `add-jatos-properties-read`）：

- [`openspec/changes/archive/2026-12-30-add-jatos-properties-read/proposal.md`](openspec/changes/archive/2026-12-30-add-jatos-properties-read/proposal.md) — 為什麼、裁定、改什麼
- [`openspec/changes/archive/2026-12-30-add-jatos-properties-read/tasks.md`](openspec/changes/archive/2026-12-30-add-jatos-properties-read/tasks.md) — 任務清單與真機實測紀錄
- [`docs/zh-TW/spec-jatos-properties.md`](docs/zh-TW/spec-jatos-properties.md) — 規範 delta（`jatos-study`）中文譯本；原文為 [`spec.md`](openspec/changes/archive/2026-12-30-add-jatos-properties-read/specs/jatos-study/spec.md)
