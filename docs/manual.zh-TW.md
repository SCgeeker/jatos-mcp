# jatos-mcp 使用手冊

[English](manual.en.md)

jatos-mcp 讓 AI 用戶端（Claude、其他支援 MCP 的 agent）替研究者把 study 打包、檢查、部署到 JATOS，並把資料取回來。
它適用任何能在 JATOS 上執行的 study：OSWeb、lab.js、jsPsych、PsychoPy、SurveyJS、遊戲或手寫的 HTML。

本手冊對應 jatos-mcp 0.1.0，已驗證的 JATOS 版本是 3.11.2 與 3.11.3（REST API 1.1.0）。

## 目錄

1. [它做什麼、不做什麼](#1-它做什麼不做什麼)
2. [安裝與啟動](#2-安裝與啟動)
3. [連線與憑證](#3-連線與憑證)
4. [兩道人工閘：部署與刪除](#4-兩道人工閘部署與刪除)
5. [常見工作流程](#5-常見工作流程)
6. [工具參考](#6-工具參考)
7. [拒絕訊息與疑難排解](#7-拒絕訊息與疑難排解)
8. [已知限制](#8-已知限制)
9. [附錄 A：study 來源目錄](#附錄-astudy-來源目錄)
10. [附錄 B：名詞](#附錄-b名詞)

---

## 1. 它做什麼、不做什麼

| 能力 | 說明 | 會改動伺服器 |
|---|---|---|
| 打包 | study 來源目錄 → `.jzip`；可把原生工具的匯出收編進來源 | 否 |
| 檢查 | 上線前的靜態檢查（`.jas`、檔案、`jatos.js` 接線）與伺服器身分比對 | 否 |
| 部署 | 匯入 JATOS；既有 study 就地更新 | **是**，須人開部署閘 |
| 取回資料 | 結果探索、攤平成 CSV、原樣取回資料與上傳檔案 | 否 |
| 清理 | 刪除**沒有任何結果**的 study 或 component | **是**，須人開刪除閘 |

它**不做**：

- **不產生腳本、不測試任務邏輯。** 這是各類腳本各自工具集的工作，例如 OpenSesame 由 `opensesame-osweb-mcp` 負責。
  那些工具集產出一個 study 來源目錄，交給 jatos-mcp 部署。
- **不提供 batch 與 session 的寫入工具。** batch session 與 group session 是受試者執行期正在讀寫的狀態，從外部改它等於改正在進行的實驗。這是政策，JATOS 的 API 本身做得到。
- **不修改 JATOS 本體。**

## 2. 安裝與啟動

需要 Python 3.10 以上與 [uv](https://docs.astral.sh/uv/)。jatos-mcp 比照 JATOS，從 GitHub repo 發佈，不在 PyPI：

```bash
uv tool install git+https://github.com/SCgeeker/jatos-mcp   # 安裝 jatos-mcp 與 jatos-cli
uv tool dir --bin                                           # 兩個指令所在的資料夾
uv tool upgrade jatos-mcp                                   # 日後更新
```

要改程式或跑測試時，改從原始碼安裝：

```bash
git clone https://github.com/SCgeeker/jatos-mcp.git
cd jatos-mcp
uv sync
uv run pytest            # 選用：確認環境正常
```

不想自己動手的話，見 2.3 節，請本機的 AI agent 代為安裝。

### 2.1 接上 MCP 用戶端

`command` 填 `uv tool dir --bin` 資料夾裡 `jatos-mcp` 的完整路徑（Windows 是 `jatos-mcp.exe`）：桌面 app 不一定看得到 shell 的 PATH。在 MCP 用戶端的設定檔（Claude Code 是專案根目錄的 `.mcp.json`，Claude Desktop 是 `claude_desktop_config.json`）加入：

```json
{
  "mcpServers": {
    "jatos": {
      "command": "/full/path/to/jatos-mcp",
      "env": {
        "JATOS_CREDENTIALS_FILE": "/path/to/jatos_tokens.txt"
      }
    }
  }
}
```

從原始碼執行時，把 `command`／`args` 換成 `"uv"`、`["run", "--directory", "/path/to/jatos-mcp", "jatos-mcp"]`。
Claude Code 也可以用指令註冊：`claude mcp add jatos --scope user -e JATOS_CREDENTIALS_FILE=/path/to/jatos_tokens.txt -- /full/path/to/jatos-mcp`。

`JATOS_ALLOW_DEPLOY` 與 `JATOS_ALLOW_DELETE` 先不要放，需要時再依第 4 節開啟。

設定後重新連線 server（Claude Code 用 `/mcp`），用戶端應列出 16 個工具、2 個 resource、1 個 prompt。

### 2.2 命令列

命令列提供檢查、打包與所有唯讀操作，**沒有部署與刪除指令**。這是刻意的：環境變數閘在命令列上，有 shell 的 agent 可以自己在同一行設好再呼叫，等於沒有閘。

```bash
jatos-cli --help
jatos-cli check  ./my-study
jatos-cli build  ./my-study --out ./dist/my-study.jzip
jatos-cli status --url http://localhost:9000
jatos-cli results --url https://jatos.example.org 1234
```

`jatos-cli` 是以 `uv tool install` 安裝的指令；在原始碼目錄裡則是 `uv run jatos-cli`。

| 指令 | 對應工具 |
|---|---|
| `check`、`build` | `check_jatos_study`、`build_jatos_study` |
| `check-identity`、`check-input` | `check_jatos_study_identity`、`check_jatos_study_input` |
| `status`、`studies`、`url`、`batches` | `get_jatos_status`、`list_jatos_studies`、`get_jatos_study_url`、`list_jatos_batches` |
| `properties` | `get_jatos_study_properties` |
| `results`、`export-results`、`export-files`、`export-study` | `list_jatos_results`、`export_jatos_results`、`export_jatos_result_files`、`export_jatos_study` |

### 2.3 請本機的 AI agent 代為安裝

把下面這段 prompt 貼給能在您電腦上執行指令的 AI agent（Claude Code，或有 shell 的 Claude Desktop 等）。它會安裝套件、把 server 註冊到您的 MCP 用戶端、建立憑證檔範本並確認連線。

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

這段 prompt 刻意做到三件事：token 由您自己填進憑證檔，不經過對話；agent 不碰部署閘與刪除閘；最後以 `get_jatos_status` 確認裝好了。英文版在 [README](../README.md#let-an-ai-agent-on-your-computer-install-it)。

## 3. 連線與憑證

### 3.1 伺服器網址

`url` 給 JATOS 的伺服器根網址，例如 `https://jatos.example.org` 或 `http://localhost:9000`。結尾的 `/` 與 `/jatos` 會自動去掉。
伺服器設了網址路徑前綴（`jatos.urlBasePath`）時，前綴要寫進去，例如 `https://jatos.example.org/lab`。

### 3.2 Token

在 JATOS 網頁右上角的使用者選單 → **API tokens** 建立。token 以 `jap_` 開頭。
token 的權限等於建立它的使用者：只看得到、改得了該使用者是成員的 study。

token 不必經過對話。工具的 `token` 參數留空時，依序從這兩個來源取得：

1. `JATOS_CREDENTIALS_FILE` 指向的憑證檔，依 `url` 比對；
2. `JATOS_TOKEN` 環境變數，但只在 `url` 是 `JATOS_URL` 指定的伺服器時使用；
   沒有設 `JATOS_URL`，或是別的伺服器，就在發出請求前拒絕。

憑證檔是純文字，每台伺服器一個區塊：

```text
- local
  url: http://localhost:9000
  jap_xxxxxxxxxxxxxxxxxxxxxxxx
- lab
  url: https://jatos.example.org
  jap_yyyyyyyyyyyyyyyyyyyyyyyy
```

`- 名稱` 開始一個區塊，`url:` 那行給網址，以 `jap_` 開頭的那行給 token，其他行（例如到期日註記）一律忽略。
`localhost`、`127.0.0.1`、`::1` 視為同一台，但不同 port 是不同伺服器。

任何回應、錯誤訊息與稽核紀錄都不會含有 token 的任何片段。

### 3.3 確認連線

`get_jatos_status` 回傳 API 版本、token 名稱、是否啟用，以及看得到幾個 study。
憑證問題會分成五種，訊息各不相同：沒有設定來源、來源讀不到、來源裡沒有這台、伺服器拒絕、連不上。

> 不要拿 `/jatos/api/v1/admin/status` 判斷 token 是否有效。那是管理員專用端點，一般使用者的 token 會得到 `INVALID_API_TOKEN`，看起來像 token 壞了，其實只是權限不足。

## 4. 兩道人工閘：部署與刪除

會改動伺服器的工具各有一道環境變數閘，**只能由人開**。agent 不會、也不應該自己去改設定檔或環境變數。

| 閘 | 管的工具 | 開啟值 |
|---|---|---|
| `JATOS_ALLOW_DEPLOY` | `import_jatos_study` | `1` 或 `true` |
| `JATOS_ALLOW_DELETE` | `delete_jatos_study`、`delete_jatos_component` | `1` 或 `true` |

兩道閘互不代替：開了部署閘不能刪除，開了刪除閘不能部署。閘沒開時工具一律拒絕，連 `.jzip` 都不建立。

環境變數在 **MCP server 啟動時**讀取，開閘有兩種做法：

| 做法 | 怎麼做 | 何時生效 | 適合 |
|---|---|---|---|
| 使用者層級環境變數 | Windows：`[Environment]::SetEnvironmentVariable('JATOS_ALLOW_DEPLOY','1','User')`；macOS／Linux：寫進 shell 設定檔 | **重新啟動整個 MCP 用戶端**後 | 長期開啟 |
| MCP 設定檔的 `env` | 在 2.1 節的 `env` 加 `"JATOS_ALLOW_DEPLOY": "1"` | 重新連線 server 後 | 單一專案臨時開啟 |

注意兩件事：

- 改了使用者層級環境變數後只重連 server **沒有用**。server 繼承的是用戶端啟動時的環境，必須重啟用戶端。
- 改 MCP 設定檔時，要改的是**開啟這個工作階段的專案根目錄**那一份。改錯檔案看起來一切正常，但閘門不會開。

每次部署、刪除與拒絕都寫進稽核紀錄（JSON Lines），位置由 `JATOS_MCP_AUDIT_LOG` 指定，預設 `~/.jatos-mcp/audit.jsonl`。紀錄包含是哪個 study（`study_id`、`study_uuid`）與 token 來自哪裡（參數、憑證檔、環境變數），不含 token 本身。

## 5. 常見工作流程

以下用「對 agent 說的話」加上「它會呼叫的工具」描述。參數名稱供核對；實際上由 agent 填。

### 5.1 第一次部署一個 study

前提：你已有一個 study 來源目錄（見附錄 A），例如由 `opensesame-osweb-mcp` 產生，或是 JATOS 官方範例解壓縮。

1. `check_jatos_study(source_dir)`：零錯誤才繼續。警告逐條看過，見 7.2 節。
2. `check_jatos_study_identity(url, source_dir=…)`：確認 `combination` 是 `new`，沒有 `collisions`。
3. 人開部署閘。
4. `import_jatos_study(url, source_dir=…)`：回傳 `study_id`、`run_url`（受試連結）、`jatos_gui_url`。

伺服器上已有同標題的 study 時，第 4 步會拒絕，因為這通常是原生工具重新匯出、換了 uuid 的同一個 study。確定要新建另一個 study 才加 `confirm_new_study=True`。

### 5.2 收編原生工具的匯出

lab.js builder、jsPsych Builder、OSWeb 每次匯出都可能換掉 uuid，PsychoPy、SurveyJS、PsyToolkit 則根本沒有 `.jas`。**不要直接部署原生匯出**，先把它收編進一個長期保存的來源目錄：

```text
build_jatos_study(source_dir="./my-study", adopt_from="./exports/my-study-v3.jzip")
```

- 來源目錄還不存在或沒有 `.jas` 時，第一次收編會建立它（沒有 `.jas` 的匯出要給 `study_title`，多個 HTML 時要給 `components`）。之後 uuid 就固定了。
- 匯出提供 assets 與每個 component 的 `htmlFilePath`、標題、componentInput；來源保有 uuid、標題、`dirName`、studyInput、batch 與其他設定。
- component 依位置配對，數量不同時給 `component_map`（每個匯出 component 對應的來源索引，`null` 代表新 component）。
- 收編會**改寫來源目錄**，舊版留在 `<source>.adopt-backup/`。結果有錯誤時不會換入。
- 匯出檔的 study uuid 與來源不同時，結果的 `adopt.uuid_mismatch` 會列出兩邊的 uuid，`adopt.notes` 說明原因。lab.js 與 jsPsych Builder 每次匯出都換 uuid，屬正常；OpenSesame／OSWeb 會沿用 uuid，所以很可能是**拿錯了匯出檔**。來源會保留自己的標題，匯入時的標題比對看不出來，請在匯入前確認。

**這個 study 已經在 JATOS 上了**（例如之前用 OSWeb 的「Publish to JATOS」發布過）：第一次收編要以線上版為底，否則下次匯入會多出一個 component、把線上那個轉成 inactive。

```text
export_jatos_study(url, study_uuid_or_id=1234, out_path="./seed.jzip")
build_jatos_study(source_dir="./my-study", adopt_from="./exports/latest.jzip", seed_from="./seed.jzip")
```

收編之後，這個 study 只用 jatos-mcp 部署。原生工具的發布功能會換掉 studyInput、`endRedirectUrl` 與 component，兩者不能交替使用。

### 5.3 更新正在收案的 study

就地更新保留 study id、受試連結、所有結果、batch 與 batch session，替換的是腳本、assets、componentInput 與 studyInput。**作答到一半的受試者會繼續跑舊版**，資料寫進同一個 component，只能靠 build_id 區分（見 5.4）。

1. `check_jatos_study_identity(url, source_dir=…)`：`combination` 應為 `update`；留意 `deployer` 提示（上次部署可能不是出自本工具）與 `online_study.locked`。
2. `check_jatos_study_input(url, source_dir=…)`：有人在 JATOS 網頁上改過 study input 時會列出差異。要保留線上的修改，加 `write_back=True` 寫回來源。
3. `import_jatos_study(url, source_dir=…, overwrite_study_id=1234)`。

更新受下列條件把關，第一次呼叫被拒絕時，訊息會說明這次更新會改變什麼：

| 條件 | 需要的參數 |
|---|---|
| 伺服器上有同 uuid 的 study | `overwrite_study_id`，且等於該 study 的 id |
| 線上 study input 與來源不同 | `confirm_study_input_change=True`，或先寫回來源 |
| 標題不同；active component 數或 assets 總大小相差兩倍以上；會停用線上 active 的 component | `confirm_content_change=True` |
| study 被鎖定 | 先在 JATOS 網頁解鎖 |

**一定保留**的線上設定：`endRedirectUrl`、`studyEntryMsg`、comments、linearStudy、allowPreview、groupStudy，以及每個沿用 component 的 comments 與 reloadable。
`endRedirectUrl` 請在 JATOS 網頁上自己填；`end_redirect_url` 參數只在線上是空白時才寫入，從不覆寫人填的值。

### 5.4 讓資料帶著版本標記

每次打包，jatos-mcp 都會算出 12 碼的 `build_id`，放在 `jatos.studyInput.jatos_mcp_build_id`。請讓腳本在每一筆送出的資料裡記下它，例如 jsPsych：

```js
jatos.onLoad(function () {
  jsPsych.data.addProperties({ build_id: jatos.studyInput.jatos_mcp_build_id });
});
```

assets 裡沒有任何地方讀這個值時，`check_jatos_study` 會給 `BUILD_ID_NOT_READ` 警告。同一份來源打包兩次，`build_id` 不變。

### 5.5 取回資料

1. `list_jatos_results(url, study_uuid_or_id=…)`：幾筆結果、各狀態（FINISHED、STARTED、ABORTED…）各幾筆、幾位受試者。
2. 依資料形狀選一個：
   - **每列是一個 JSON 物件**（OSWeb、jsPsych 的常見形狀）：`export_jatos_results(…, out_csv="data.csv")`，攤平成一張 CSV，前三欄是 `jatos_result_id`、`worker_id`、`studyState`。只要完成的加 `state="FINISHED"`。這三欄永遠是 JATOS 的值；腳本若記了同名變數，會保留在 `script_<名稱>` 欄（例如 `script_worker_id`），並列在回應的 `renamed_columns`。
   - **其他形狀或有上傳檔案**（CSV、純文字、錄音、圖檔）：`export_jatos_result_files(…, out_dir="./raw")`，原樣寫出，另附 `index.csv` 標明每份資料屬於哪個 component。資料夾裡若有上次匯出、這次不會覆寫的結果檔，會拒絕且什麼都不寫，請改用新資料夾；結果增加後重新匯出到同一個資料夾則可以。
3. 計算人數請用 `<檔名>.results.csv`，匯出時會寫在主 CSV 旁邊（回應的 `results_csv`）：每筆結果一列，含沒有資料的結果。`data_status` 為 `data`、`no_rows`（有資料檔，但沒有任何一列進來）或 `no_data_file`。主 CSV 只有 trial 列，沒有留下資料的受試者不在裡面。
4. 檢查回應的 `unparsed_lines`、`results_without_rows`、`results_without_data_file` 與 `component_results_without_data_file`：不是 0 或空清單，就表示 CSV 裡少了資料。

`include_context=True` 會把瀏覽器、螢幕、開始時間等欄位加進每一列。只有按過「結束」的結果才有這些欄位，**不要拿它的缺席當排除受試者的依據**，那會剛好排除所有中途離開的人。

讀資料的工具預設不取受試連結（`with_run_url=False`），因為向 JATOS 要 study code 會在沒有連結的 batch 上建立一個。需要連結時用 `get_jatos_study_url`。

MCP 用戶端也可以直接用 prompt `/download_jatos_data` 走完這個流程。

### 5.6 uuid 撞號

拿範例或別人的 study 當起點、複製一份來源再改，都會沿用原本的 uuid。`check_jatos_study_identity` 的 `collisions` 會列出撞到別的 study 的 component 或 batch uuid；`import_jatos_study` 會在上傳前拒絕。
處理方式是給來源一個新身分：

```text
build_jatos_study(source_dir="./my-study", new_identity=True)
```

它把 study、component、batch uuid 全部換新並寫回來源，舊 `.jas` 留在 `<source>.identity-backup/`。

身分比對只看得到 token 使用者是成員的 study。官方範例被許多人匯入過，在共用伺服器上它們的 uuid 可能已屬於別人的 study；
這時 JATOS 會以 HTTP 403 拒絕上傳，結果會帶 `hint`，指向同樣的處理方式。在共用伺服器上以官方範例為起點時，請一開始就用 `new_identity=True`。

### 5.7 清掉沒有結果的 study 或 component

反覆匯入會留下 inactive 的 component，練習用的 study 也會累積。刪除只限**一筆結果都沒有**的對象：

1. `check_jatos_study_identity` 的 `online_components` 列出每個 component 的結果筆數，以及能不能刪。
2. 人開刪除閘。
3. `delete_jatos_component(url, study_id=…, component_id=…, component_uuid=…)`，或 `delete_jatos_study(url, study_id=…, study_uuid=…)`。

id 與 uuid 都要給，而且必須指向伺服器上的同一個對象。結果筆數在 DELETE 前一刻讀取，讀不到就拒絕。啟用中的 component 另需 `confirm_active=True`。鎖定的 study 一律拒絕。
**不要刪除連結仍在流通的 study**：讀取筆數與刪除之間開始作答的受試者看不到。

### 5.8 讀取 study 的設定

不開網頁也能看伺服器上的設定：

```text
get_jatos_study_properties(url, study_uuid_or_id=1234)
```

或 `jatos-cli properties 1234 --url …`。回應包含 study 的屬性（含匯入時保留的六項線上設定）、依順序排列的每個 component 及其 input、
每個 batch 的人數上限、worker type、comments 與 input，以及 `member_count`（不回傳成員的使用者名稱）。`missing_fields` 列出伺服器沒有回傳的欄位：它們顯示為 null，但意思是「不知道」，不是「空值」。input 同時有 `raw`（原樣）與
`value`（解析後的 JSON）；比對請用 `value`，因為 JATOS 可能重排存放文字的空白。這個呼叫只對該 study 發一個 GET，不會建立 study code。要修改設定請到 JATOS 網頁。

## 6. 工具參考

所有工具都不丟例外。成功時回傳一個物件，含 `ok: true`、一行 `summary` 與各工具的欄位；失敗時 `ok: false` 加 `error`。針對單一 study 的工具一律帶 `study_id`、`study_uuid`、`run_url`、`jatos_gui_url`。

### 6.1 本機（不連伺服器）

| 工具 | 參數 | 回傳重點 |
|---|---|---|
| `check_jatos_study` | `source_dir` | `ok`（零錯誤）、`errors`、`warnings`、`study`、`components`、`wiring` |
| `build_jatos_study` | `source_dir`、`out_path`、`adopt_from`、`seed_from`、`component_map`、`components`、`study_title`、`new_identity` | `jzip_path`、`sha256`、`build_id`、`study_uuid`、`component_uuids`、`warnings` |

### 6.2 唯讀（只發 GET，或取結果用的 POST）

| 工具 | 參數 | 回傳重點 |
|---|---|---|
| `get_jatos_status` | `url`、`token` | `api_version`、`token_name`、`token_active`、`study_count` |
| `list_jatos_studies` | `url`、`token` | study 清單：`id`、`uuid`、`title`、`locked` |
| `get_jatos_study_url` | `url`、`study_uuid`、`batch_id`、`worker_type` | `run_url`（study code 連結）、`study_code` |
| `list_jatos_batches` | `url`、`study_uuid_or_id` | 每個 batch 的 `active_worker_types`、`is_default`、人數上限（`maxActiveMembers`、`maxTotalMembers`、`maxTotalWorkers`）、`uuid`、`comments`、`batch_input` |
| `get_jatos_study_properties` | `url`、`study_uuid_or_id` | `study`（全部 study 屬性，`study_input` 含原文 `raw` 與解析後 `value`）、`components`（依順序，含 `component_input`）、`batches`、`member_count`（不含使用者名稱）、`missing_fields`；只發一次 GET，不取 study code |
| `check_jatos_study_identity` | `url`、`source_dir` | `combination`、`collisions`、`advice`、`online_study`、`online_components`、`deployer` |
| `check_jatos_study_input` | `url`、`source_dir`、`write_back` | `same`、`only_in_source`、`only_on_server`、`changed`、`written_back` |
| `export_jatos_study` | `url`、`study_uuid_or_id`、`out_path` | `jzip_path`、`bytes` |
| `list_jatos_results` | `url`、`study_uuid_or_id`、`batch_id`、`with_run_url` | `result_total`、`by_state`、`worker_count` |
| `export_jatos_results` | `url`、`study_uuid_or_id`、`out_csv`、`batch_id`、`component_id`、`state`、`include_context`、`with_run_url` | `out_csv`、`row_count`、`renamed_columns`、`results_csv`、`result_count`、`unparsed_lines`、`results_without_rows`、`results_without_data_file`、`component_results_without_data_file` |
| `export_jatos_result_files` | `url`、`study_uuid_or_id`、`out_dir`、`batch_id`、`state` | `out_dir`、`index_json`、`index_csv`、各項計數、`component_results_without_content` |

`check_jatos_study_input(write_back=True)` 會改寫本機的來源 `.jas`，不改伺服器。

### 6.3 會改動伺服器

| 工具 | 閘 | 參數 | 回傳重點 |
|---|---|---|---|
| `import_jatos_study` | `JATOS_ALLOW_DEPLOY` | `url`、`source_dir`、`jzip_dir`、`overwrite_study_id`、`confirm_content_change`、`confirm_study_input_change`、`confirm_new_study`、`end_redirect_url` | `study_id`、`run_url`、`build_id`、`components`（matched／added／deactivated）、`preserved_settings`、`online_dir_name`、`notices` |
| `delete_jatos_study` | `JATOS_ALLOW_DELETE` | `url`、`study_id`、`study_uuid` | 刪除結果與讀回確認 |
| `delete_jatos_component` | `JATOS_ALLOW_DELETE` | `url`、`study_id`、`component_id`、`component_uuid`、`confirm_active` | 刪除結果與讀回確認 |

### 6.4 Resource 與 prompt

| 名稱 | 種類 | 用途 |
|---|---|---|
| `server://build` | resource | 執行中 server 的程式指紋。改了程式碼但用戶端沒重連時，用它判斷 server 是不是還載著舊版 |
| `jatos://studies` | resource | study 清單；需在環境變數設定 `JATOS_URL` 與 `JATOS_TOKEN` |
| `download_jatos_data` | prompt | 取回資料的引導流程（5.5 節） |

## 7. 拒絕訊息與疑難排解

### 7.1 部署被拒絕

所有拒絕都發生在上傳之前，伺服器上不會留下任何東西。

| 訊息關鍵字 | 原因 | 處理 |
|---|---|---|
| `JATOS_ALLOW_DEPLOY 未設定` | 部署閘沒開 | 依第 4 節由人開閘，並重啟用戶端或重連 |
| `source_dir 是一個檔案` | 給了 `.jzip` 或原生匯出 | 先以 `build_jatos_study(adopt_from=…)` 收編（5.2） |
| check 錯誤（如 `COMPONENT_UUID_MISSING`） | 來源未轉換或不合法 | 見 7.2 |
| 同標題的 study 已存在 | 很可能是換了 uuid 的重新匯出 | 收編並 `seed_from`；確定是新 study 才 `confirm_new_study=True` |
| `overwrite_study_id` 未帶或不符 | 會覆蓋線上 study | 看過訊息列出的差異，帶上正確的 id |
| study input 不同 | 有人在網頁上改過 | `check_jatos_study_input(write_back=True)` 或 `confirm_study_input_change=True` |
| 內容量級差異 | 標題、component 數或大小變化很大 | 確認沒選錯來源後 `confirm_content_change=True` |
| 鎖定 | study 在 JATOS 上被鎖定 | 由人在網頁解鎖 |
| component／batch uuid 屬於另一個 study | uuid 撞號 | `build_jatos_study(new_identity=True)`（5.6） |
| 絕對路徑 `/assets/javascripts/jatos.js` | 伺服器有路徑前綴，會 404 | 改為相對路徑 `jatos.js` |

### 7.2 `check_jatos_study` 的錯誤與警告

**錯誤**（JATOS 會拒收，或上線就壞）：

| 代碼 | 意思 |
|---|---|
| `JAS_VERSION` | `.jas` 的 `version` 不是 0、2、3 |
| `TITLE_MISSING`、`TITLE_TOO_LONG` | 沒有標題，或超過 255 字元 |
| `DIRS_MULTIPLE`、`ASSETS_DIR_MISSING` | 頂層不是恰好一個 assets 目錄 |
| `DIRNAME_MISSING`、`DIRNAME_INVALID` | `dirName` 缺漏或含不合法字元 |
| `STUDY_UUID_MISSING`、`COMPONENT_UUID_MISSING`、`COMPONENT_UUID_DUPLICATE` | 身分不完整或重複 |
| `NO_COMPONENTS`、`HTML_PATH_MISSING`、`HTML_PATH_INVALID` | component 或其 `htmlFilePath` 有問題 |
| `HTML_FILE_MISSING`、`HTML_PATH_ESCAPES` | 檔案不存在，或路徑跳出 assets 目錄 |
| `INPUT_NOT_TEXT`、`INPUT_INVALID_JSON` | studyInput／componentInput 不是合法的 JSON 文字 |
| `WORKER_TYPE_UNKNOWN` | `allowedWorkerTypes` 含 JATOS 不認得的類型 |
| `SYMLINK` | assets 內有 symlink |

**警告**（不擋部署，但請逐條看過）：

| 代碼 | 意思 | 何時可以接受 |
|---|---|---|
| `NO_JATOS_JS` | component HTML 沒有載入 `jatos.js` | 由框架在執行期注入時 |
| `JATOS_JS_PARENT_PATH` | 以 `../jatos.js` 這類往上一層的路徑載入函式庫 | 不可接受：JATOS 把每個 component 放在 `/publix/<study result>/<component uuid>/start`，往上一層會 404，改寫 `jatos.js` |
| `NO_SUBMIT_CALL`、`NO_END_CALL` | 找不到送資料或結束 study 的呼叫 | 框架把 `jatos.*` 包起來時（lab.js、OSWeb、PsychoJS） |
| `BUILD_ID_NOT_READ` | 腳本沒讀 `jatos_mcp_build_id` | 確定不會在收案中更新時 |
| `ABSOLUTE_PATH`、`PLAIN_HTTP` | 以絕對路徑或 `http://` 載入資源 | 很少；換伺服器或在 HTTPS 下會壞 |
| `DIRNAME_MISMATCH` | 目錄名稱與 `dirName` 不同 | 通常可以；JATOS 匯入時會改名 |

警告只是靜態掃描的結果。確認 study 真的送得出資料，要實際跑一次，這是各腳本工具集的工作。

### 7.3 其他

| 狀況 | 原因 | 處理 |
|---|---|---|
| 改了環境變數，工具還是說閘沒開 | server 繼承的是用戶端啟動時的環境 | 重啟 MCP 用戶端；或確認改的是正確的 `.mcp.json` |
| 修了 bug，行為還是舊的 | 用戶端還載著舊的 server | 讀 `server://build` 比對指紋，重連 server |
| `run_url` 是 `null` | 讀資料的工具預設不取連結，或該 batch 沒開這種 worker type | 看 `run_url_error`；用 `get_jatos_study_url` 或 `list_jatos_batches` |
| 身分檢查沒有撞號，匯入卻回 HTTP 403 | uuid 屬於您不是成員的 study（共用伺服器上的官方範例常見） | 依 `hint`：`build_jatos_study(new_identity=True)`（5.6） |
| 匯入後 assets 目錄名稱多了 `_2` | 伺服器上已有同名目錄 | 正常；回應的 `online_dir_name` 是實際名稱 |
| Windows 上 JATOS 的 `loader.bat` 從其他磁碟啟動失敗 | 腳本切換目錄時沒換磁碟 | 先切到 JATOS 所在的磁碟再啟動 |

## 8. 已知限制

- **作答中更新**：更新前開始作答的受試者跑舊版，資料進同一個 component，只能靠 build_id 區分。
- **刪除的時間窗**：筆數檢查與 DELETE 之間開始作答的受試者看不到。
- **身分比對只看得到 token 使用者是成員的 study。** 別的使用者的 study 撞號時，要到 JATOS 匯入那一步才會發現（HTTP 403，結果帶 `hint`）。
- **帶網址路徑前綴的伺服器**：用絕對路徑載入 `jatos.js` 的 study 會被拒絕；其餘功能已在 `/lab/` 前綴下實測。
- **群組 study** 可以打包、部署與取回資料，但沒有在多位受試者同時作答的情況下實測過。
- **不直接編輯 study 與 batch 屬性。** batch 屬性（worker type、人數上限、batchInput 等）依政策唯讀（design D7）；study 的六項線上設定（`endRedirectUrl`、`studyEntryMsg`、comments、linearStudy、allowPreview、groupStudy）在匯入時保留，其他 study 屬性只能經由來源 `.jas` 匯入改變。這些屬性可用 `get_jatos_study_properties` 與 `list_jatos_batches` 讀取；修改請在 JATOS 網頁上進行。JATOS REST API 1.1.0 其實提供 PATCH 端點（`/studies/{id}/properties`、`/batches/{id}`），這是 jatos-mcp 自己的設計選擇，不是 JATOS 的限制。
- **靜態檢查不等於執行期驗證**，見 7.2 節。

## 附錄 A：study 來源目錄

來源目錄就是 JATOS `.jzip` 解開的樣子：

```text
my-study/
├── my-study.jas      # study 屬性檔（JSON，"version": "3"）
└── <dirName>/        # assets：HTML、JS、CSS、媒體
    ├── index.html    # componentList[i].htmlFilePath 指向的檔案
    └── …
```

從 JATOS 匯出的 study 與 jatos.org 的官方範例，解壓縮就是合法的來源目錄。完整規則（身分、`jatos.js` 接線、studyInput 的所有權）見交接契約文件。

## 附錄 B：名詞

| 名詞 | 意思 |
|---|---|
| study | JATOS 上的一個研究，有自己的 id、uuid 與受試連結 |
| component | study 裡的一頁 HTML，依序執行 |
| batch | 連結與結果的歸屬單位，各自開關五種 worker type |
| worker type | 受試連結的種類：Personal Single／Multiple、General Single／Multiple、MTurk |
| study code | 受試連結 `<url>/publix/<code>` 裡的代碼 |
| `.jas` | study 屬性檔，`.jzip` 裡的 JSON |
| `.jzip` | JATOS 的 study 封存檔（zip） |
| studyInput | study 層級的 JSON 設定，腳本以 `jatos.studyInput` 讀取 |
| 來源目錄 | 長期保存、身分固定的那一份 study，所有部署都從它出發 |
| 收編（adopt） | 把原生工具的匯出併進來源目錄，保留來源的身分 |
| 就地更新 | 以同一個 uuid 重新匯入，保留 id、連結與結果 |
| build_id | 每次打包算出的 12 碼版本標記 |
