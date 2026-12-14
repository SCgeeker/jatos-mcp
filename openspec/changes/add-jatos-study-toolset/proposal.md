# add-jatos-study-toolset — 把 JATOS client 從 OpenSesame 專用泛化成任何 study 都能用

## Why

JATOS 對腳本只有一條要求：component 是一份載入 `jatos.js` 的 HTML。官方範例因此涵蓋
問卷（SurveyJS、表單）、行為實驗（OSWeb、jsPsych、lab.js、PsychoPy、PsyToolkit）、
單人遊戲（Phaser、p5.js、WebGL）與多人即時互動。

但我們現有的 JATOS client 寫在 `opensesame-osweb-mcp` 的 Server A 裡，而且分成兩半：

| 這一半與腳本類型**無關** | 這一半**綁死** OpenSesame |
|---|---|
| 連線與憑證解析、URL 正規化、錯誤 body 透傳 | `_make_jzip`／`_build_jzip_manifest` 的輸入是 `OSExperiment` 物件 |
| 部署閘、覆蓋閘、鎖定檢查、就地更新、線上設定保留 | `componentList` 固定一個 component（`"OSWeb experiment"`） |
| study code 受試連結、batch 唯讀探索 | study 身分存在 `.osexp` 的 `set jatos_uuid` |
| 結果探索與匯出、稽核紀錄 | `build_id` 注入 OpenSesame 腳本、由 logger 逐列記錄 |

左半已在三台伺服器上實機驗收過，是這個專案最貴的資產；右半讓它只能服務一種腳本。
每做一種新腳本的工具集（jsPsych、問卷、遊戲）就重寫一次左半，是不該發生的重複。

## 範圍（使用者裁定，2026-12-14）

1. **只做腳本的打包、檢查、部署與取回資料。**
2. **不做腳本的生成與測試**——各類腳本需要各自的工具集，如同 `opensesame-osweb-mcp` 之於 OpenSesame。
3. 程式存放在 fork `SCgeeker/JATOS-MCP-dev` 的新分支。

由第 2 點推得的界線：「檢查」指**部署層**的靜態檢查（包得起來、JATOS 收得下、`jatos.js` 有接上）；
任務邏輯對不對、畫面對不對、計時準不準，屬於各腳本工具集的「測試」，本工具集不碰。
所以原草案裡的「無頭執行驗證」與「逐類型擴充」**移出**本工具集。

## What Changes

- **新增 capability `jatos-study`**：定義「study 來源目錄」——與類型無關的交接介面
  （一份 `.jas` ＋ 一個 assets 目錄，也就是 `.jzip` 解開的樣子）。
- **新增套件 `jatos-mcp/`**（Python 3.13／uv／`mcp[cli]`／`httpx`，不相依 `libopensesame`）。
- **工具**（暫名，動詞取自既有允許清單）：

  | 工具 | 來源 | 說明 |
  |---|---|---|
  | `build_jatos_study` | 新 | 來源目錄 → `.jzip`；決定性輸出；寫入 `build_id` |
  | `check_jatos_study` | 新 | 靜態檢查：manifest、身分、檔案、`jatos.js` 接線 |
  | `import_jatos_study` | 搬移＋泛化 `jatos_import_study` | 多 component；三道閘、就地更新、線上設定保留全數沿用 |
  | `get_jatos_status`、`list_jatos_studies` | 搬移 | 連線、token、study 清單 |
  | `get_jatos_study_url`、`list_jatos_batches` | 搬移 | study code 受試連結；batch 唯讀 |
  | `list_jatos_results`、`export_jatos_results` | 搬移＋擴充 | 結果資料不假設格式；新增上傳檔案（`/results/files`） |

- **CLI**：同一組功能的命令列入口，供人與腳本使用。
- **搬移是複製，不是剪下**：本 change **不修改** `opensesame-osweb-mcp`。

## 不在本 change 內

- 任何腳本生成、範本、無頭執行、畫面截圖。
- batch／batch session／group session 的寫入（政策沿用；見 design D7）。
- 修改 JATOS 本體（`app/`、`modules/`、`conf/`）。
- `opensesame-osweb-mcp` 改為呼叫本工具集（另開 change）。

## 待裁定

> 第 1、2 項已於 2026-12-14 裁定：**Apache-2.0**；**CLI 第一版不提供部署**。

1. **授權**：`opensesame-mcp` 宣告 `GPL-3.0-or-later`，本 fork 是 JATOS 的 `Apache-2.0`。
   把前者的程式碼搬進來，`jatos-mcp/` 要採哪個授權？（design D8）
2. **CLI 的部署閘**：MCP 的閘靠「server 啟動時讀環境變數、agent 改不到」。CLI 由 shell 啟動，
   有 shell 的 agent 可以自己寫 `JATOS_ALLOW_DEPLOY=1 …`，閘形同虛設。CLI 要不要有部署指令？（design D6）
3. **`build_id` 放哪裡**：提案放 `studyInput` 的保留鍵，需要實測就地更新時的行為。（design D5）
4. **多人研究**：`groupStudy: true` 的 study 本工具集照樣打包部署，但條件分派與多人狀態用到的
   batch／group session 維持唯讀——確認這是你要的。（design D7）

## Impact

- 新增：`jatos-mcp/`（本分支）。不影響 JATOS 的 sbt 建置與測試。
- 影響的規範：新增 `jatos-study`；`mcp-interface`、`jatos-pipeline` 中與類型無關的要求於實作時逐條搬入（tasks §3）。
- 驗收用 fixture：fork 內既有的 `test/resources/potato_compass.jzip`，加上官方範例
  Hello World、jsPsych Go/NoGo、SurveyJS 問卷、2048（下載後放 `jatos-mcp/tests/fixtures/`，需確認各自授權）。
- 風險：就地更新在**多 component** study 上的行為尚無實機證據（現有驗收全是單 component）。
