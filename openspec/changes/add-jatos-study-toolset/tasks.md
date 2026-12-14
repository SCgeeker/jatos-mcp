# Tasks — add-jatos-study-toolset

> 範圍：打包、檢查、部署、取回資料。**不含**腳本生成與測試（各腳本工具集負責）。
> ⚠️ 本 change **不得**修改 JATOS 本體（`app/`、`modules/`、`conf/`、`build.sbt`），
> 也**不得**修改 `opensesame-osweb-mcp`。
> ⚠️ 部署閘只能由人開。agent 不得設定 `JATOS_ALLOW_DEPLOY`、不得改 `.mcp.json`。

## 0. 裁定（開工前）
- [x] 0.1 範圍：只做打包、檢查、部署、取回資料（使用者，2026-12-14）
- [x] 0.2 存放處：fork `SCgeeker/JATOS-MCP-dev` 的新分支（使用者，2026-12-14）
- [x] 0.3 授權：比照 JATOS parent repo，採 **Apache-2.0**（使用者，2026-12-14；design D8）
- [x] 0.4 CLI 第一版**不提供**部署指令（使用者同意，2026-12-14；design D6）
- [ ] 0.5 確認 design D1（以 `.jas` 為交接介面）、D3（接線檢查為警告）、D5（`build_id` 放 `studyInput`）

## 1. Spec（先於程式碼）
- [x] 1.1 `jatos-study` ADDED：study 來源目錄的定義、身分、打包、檢查、分工界線（本 change 的 delta）
- [ ] 1.2 依 §0 的裁定修訂 delta
- [ ] 1.3 `openspec validate add-jatos-study-toolset --strict` 通過（需要 openspec CLI；本次未執行）

## 2. 骨架
- [x] 2.1 `jatos-mcp/pyproject.toml`（全 ASCII；Python 3.13；`mcp[cli]<2`、`httpx`；無 `opensesame-*`）
      `mcp` 釘在 1.x：2.x 把 `FastMCP` 改名為 `MCPServer`，搬來的程式用的是 1.x API。升級另開 change。
- [x] 2.2 `src/jatos_mcp/server.py` 可由 stdio 啟動，且**以腳本方式啟動**也能匯入（`test_script_launch.py`）
- [x] 2.3 `jatos-mcp/LICENSE`（Apache-2.0）
- [x] 2.4 確認 fork 的 `.gitignore` 不會吞掉 `jatos-mcp/` 內需要的檔案（它忽略 `target`、`logs` 等名稱）

## 3. 原樣搬移 JATOS client（design D9：先搬、測試綠、再泛化）
- [x] 3.1 憑證解析（`_credentials.py`）與其測試
- [x] 3.2 URL 正規化、錯誤 body 透傳、稽核紀錄（`_jatos_base`、`_jatos_http_error`、`_jatos_exc_text`、`_audit`）
- [x] 3.3 `get_jatos_status`、`list_jatos_studies`
- [x] 3.4 `get_jatos_study_url`、`list_jatos_batches`（study code；batch 唯讀）
- [x] 3.5 `list_jatos_results`、`export_jatos_results`
- [ ] 3.6 `mcp-interface` 中與類型無關的要求逐條搬入本目錄的 `specs/`，每條標明來源
- [x] 3.7 搬來的測試在新套件內全綠：**78 passed、4 skipped**（基準，2026-12-14；合成 fixture 加入後 4 個 skip 轉為通過）。
      4 個 skip 需要 `jatos_results_drm.zip`（真機擷取的結果檔，留在私有來源 repo，不進這個公開 fork）；
      呼叫 `jatos_import_study` 的 25 個測試延到 §6，清單見 `tests/PORTING.md`。
- [x] 3.8 工具改名為 `<verb>_<noun>`：`get_jatos_status`、`list_jatos_studies`、`get_jatos_study_url`；
      稽核紀錄改為 `JATOS_MCP_AUDIT_LOG`／`~/.jatos-mcp/audit.jsonl`（與搬移分開提交）

## 4. `build_jatos_study`
- [x] 4.1 來源目錄 → `.jzip`；同樣輸入兩次打包位元組相同（`src/jatos_mcp/build.py`）
- [x] 4.2 寫入 `build_id`（依 design D5 的提案；0.5 尚待確認）
- [x] 4.3 round-trip：`potato_compass.jzip` 解開 → 打包 → 再解開，`.jas` 與 assets 內容相同
- [x] 4.4 官方範例 round-trip。官方已無 jsPsych Go/NoGo，改用 jsPsych 7 Simple Reaction Time；
  入庫：Hello World、jsPsych 7、SurveyJS、2048、Drawing（2 component＋上傳檔）、Group Chat（group study）。
  JATOS_examples 為 Apache-2.0（`tests/fixtures/examples/README.md`）。另以 `JATOS_EXAMPLES_DIR` 跑全部 27 個範例：全過

- [x] 4.5 收編原生匯出（design D1 adopt）：`build_jatos_study(adopt_from=…)`；身分、studyInput、batchList 由來源持有；
  component 依位置配對、數量不同需 `component_map`；無 `.jas` 時一次性建立（`tests/test_adopt.py`）
- [x] 4.5b 本機實測回饋：第一次 adopt 可 `seed_from` 線上 study 的 JATOS 匯出（新增唯讀 `export_jatos_study`）；
  單一目錄名與 `dirName` 不同改為警告、打包時寫在 `dirName/` 下（`tests/test_seed_and_study_input.py`）
- [x] 4.6 以真實原生匯出驗收 adopt——本機 JATOS 3.11.2（127.0.0.1:9000）實測，2026-12-14，產物不入公開庫：
  OSWeb（study 193，seed_from＋就地更新，component 4→4）、jsPsych Builder 4.4.0（`DIRNAME_MISMATCH` 為警告、打包在 `experiment_0.1.0/`）、
  lab.js builder（使用者自己的匯出，study 206）：check 零錯誤、adopt 保留身分、匯入與覆蓋維持 id／uuid／component、打包位元組可重現。
  直接重匯原生檔也會就地覆蓋，但 studyInput 被清成 null（D5 的實證）。
  - [x] 4.6a lab.js builder 第二次匯出同一 study：assets 相同，但 study／component／batch uuid 全換新（實測證實）。
    adopt 進既有來源後覆蓋，仍是 study 206（1 component）；直接匯入原生檔則成為新 study 207，dirName 被 JATOS 改名為 `study_2`。

## 5. `check_jatos_study`
- [x] 5.1 錯誤級各項（design D3），每項一個壞掉的 fixture（`tests/test_check.py`）
- [x] 5.2 警告級各項，每項一個 fixture；官方範例**零錯誤**
- [x] 5.3 官方範例各自觸發的警告見 `evidence-build-check.md`

## 6. `import_jatos_study`（泛化）
- [ ] 6.1 輸入改為 study 來源目錄；閘門順序與拒絕訊息沿用
- [ ] 6.2 **待查**：多 component study 就地更新時，JATOS 如何處理來源中已不存在的線上 component（本機 JATOS 實測，先於規範）
- [ ] 6.3 依 6.2 的結果寫入規範，再實作多 component 的配對與線上設定保留
- [ ] 6.4 內容量級比較改為「標題、component 數、assets 總大小」
- [x] 6.5 就地更新後線上 `studyInput` 會整份換成 `.jas` 值（原始碼＋本機 3.11.2 實測；design D5 (b)）
- [x] 6.6a `check_jatos_study_input`：匯入前比對伺服器與來源的 studyInput，可 `write_back`（只發 GET）
- [ ] 6.6b `import_jatos_study` 的 pre-flight 呼叫 6.6a，有差異需明示確認

## 7. 取回資料的擴充
- [ ] 7.1 結果資料不假設格式：每筆 component result 原樣存檔，另附 metadata
- [ ] 7.2 上傳檔案：`POST /jatos/api/v1/results/files`
- [ ] 7.3 匯出結果標明每筆的 component（多 component study 必需）

## 8. CLI（依 0.4）
- [ ] 8.1 `build`、`check`、`status`、`studies`、`url`、`batches`、`results`
- [ ] 8.2 CLI 與 MCP 共用同一組函式，不各寫一份

## 9. 驗收（需要人開部署閘、本機 JATOS）
- [ ] 9.1 四個官方範例：`check` 零錯誤 → `build` → `import`（全新）→ 受試連結可開啟
- [ ] 9.2 其中一個改動後再次 `import`（就地更新）：study id、連結、既有結果不變
- [ ] 9.3 人工作答一次後 `export_jatos_results` 取回該筆資料
- [ ] 9.4 更新 `jatos-mcp/README.md` 的狀態與用法
