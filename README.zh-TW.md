# jatos-mcp — JATOS 的 AI client 工具集（MCP／CLI）

[English](README.md)

> **狀態：打包、檢查、部署、取回資料四項都已實作，測試全數通過。**
> 已在本機 JATOS 3.11.2 與 3.11.3 上驗收（見
> [`openspec/changes/add-jatos-study-toolset/tasks.md`](openspec/changes/add-jatos-study-toolset/tasks.md)）。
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
   如果 git 要求帳號密碼或回報找不到 repository，請停下來告訴我：repo 可能還沒公開。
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
uv run pytest
uv run jatos-mcp                 # MCP server（stdio）
uv run jatos-cli --help          # 命令列（不含部署與刪除）
```

## 工具

| MCP 工具 | 作用 | 會改動伺服器 |
|---|---|---|
| `check_jatos_study`、`build_jatos_study` | 靜態檢查；打包（可收編原生匯出） | 否 |
| `import_jatos_study` | 部署：全新匯入或就地更新 | **是**（須人開 `JATOS_ALLOW_DEPLOY`） |
| `check_jatos_study_input`、`check_jatos_study_identity`、`export_jatos_study` | 匯入前比對 study input；比對身分（uuid 撞號、同名、鎖定、遺留的 component）；下載 study 的 JATOS 匯出 | 否 |
| `delete_jatos_study`、`delete_jatos_component` | 刪除**沒有結果**的 study 或 component | **是**（須人開 `JATOS_ALLOW_DELETE`，與部署閘各自獨立） |
| `get_jatos_status`、`list_jatos_studies`、`get_jatos_study_url`、`list_jatos_batches` | 連線、清單、受試連結、batch | 否 |
| `list_jatos_results`、`export_jatos_results`、`export_jatos_result_files` | 結果探索；攤平成 CSV；原樣取回資料與上傳檔案 | 否 |

部署只接受**已轉換的 study 來源目錄**：原生匯出（lab.js、jsPsych Builder、OSWeb…）請先用
`build_jatos_study(adopt_from=…)` 收編，否則會被拒絕。命令列沒有部署與刪除指令，是刻意的（design D6）。

來源的 uuid 若與伺服器上**另一個** study 撞號（複製來的來源、拿範例當起點），匯入會在上傳前被拒絕；
以 `build_jatos_study(new_identity=True)` 給來源新的身分。刪除只限沒有結果的對象，有一筆結果就拒絕（design D12、D13）。

本工具集是獨立的 Python 套件，與 JATOS 本體互不相依、不修改 JATOS。查證端點的權威依據是 JATOS 對應版本的
[`jatos-api.yaml`](https://github.com/JATOS/JATOS/blob/v3.11.3/jatos-api.yaml) 與
[`modules/gui/conf/gui.routes`](https://github.com/JATOS/JATOS/blob/v3.11.3/modules/gui/conf/gui.routes)（後者才有參數名、可選性與預設值）。
本工具集最初在 JATOS 原始碼的 fork 中開發，開發紀錄見 `openspec/changes/add-jatos-study-toolset/`。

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

## 已知限制

- **帶網址路徑前綴的 JATOS（`jatos.urlBasePath`）**：以絕對路徑 `/assets/javascripts/jatos.js` 載入函式庫的 study
  在這類伺服器上載不到函式庫（實測回 404），`import_jatos_study` 會在發出任何請求之前拒絕，請改用相對路徑
  `jatos.js`。匯入、作答、取回結果與就地更新已在帶 `/lab/` 前綴的 JATOS 3.11.3 上實測。
- **放在 assets 子資料夾裡的 component 頁面仍要寫 `jatos.js`**，不要寫 `../jatos.js`：JATOS 把每個 component 都放在
  `/publix/<study result>/<component uuid>/start` 提供，往上一層會回 404。`check_jatos_study` 會對這種寫法提出警告（`JATOS_JS_PARENT_PATH`）。
- 已驗證的 JATOS 版本是 3.11.2（完整驗收）與 3.11.3（前綴測試），REST API 皆為 1.1.0。

## 文件

- [`docs/manual.zh-TW.md`](docs/manual.zh-TW.md) — 使用手冊：安裝、憑證、部署與刪除閘、常見工作流程、工具參考、疑難排解
- [`openspec/project.md`](openspec/project.md) — 專案脈絡、版本目標、與其他工具集的分工
- [`openspec/changes/add-jatos-study-toolset/proposal.md`](openspec/changes/add-jatos-study-toolset/proposal.md) — 為什麼、改什麼、待裁定事項
- [`openspec/changes/add-jatos-study-toolset/design.md`](openspec/changes/add-jatos-study-toolset/design.md) — 設計決定與理由
- [`openspec/changes/add-jatos-study-toolset/tasks.md`](openspec/changes/add-jatos-study-toolset/tasks.md) — 任務清單
- [`openspec/changes/add-jatos-study-toolset/specs/jatos-study/spec.md`](openspec/changes/add-jatos-study-toolset/specs/jatos-study/spec.md) — 規範 delta
