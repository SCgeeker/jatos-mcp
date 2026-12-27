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
- [x] 0.5 確認 design D1（以 `.jas` 為交接介面）、D3（接線檢查為警告）、D5（`build_id` 放 `studyInput`）：
      三項維持原方向並各補一項修正（收編、偵測規則、study input 歸來源），使用者 2026-12-14 同意合併 PR #1／#2
      與第 4 步時採納，並經本機 JATOS 驗證（評估結論見 design D1、D3、D5）

## 1. Spec（先於程式碼）
- [x] 1.1 `jatos-study` ADDED：study 來源目錄的定義、身分、打包、檢查、分工界線（本 change 的 delta）
- [x] 1.2 依 §0 的裁定修訂 delta（收編、study input、已轉換來源、uuid 配對、結果檔、CLI、身分對照、刪除皆已寫入）
- [x] 1.3 `openspec validate add-jatos-study-toolset --strict` 通過
  （2026-12-15，openspec CLI 2.4.1：`Change 'add-jatos-study-toolset' is valid`。為此把每條 requirement 的本文
  收到 500 字元內：`jatos-study` 過長的條目拆成多條（20 條變 37 條，原有 scenario 全數保留，另加 3 個），
  理由與證據移到 `rationale.md`；`mcp-interface` 的來源對照移到 design.md 的表格。）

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
- [x] 3.6 `mcp-interface` 中與類型無關的要求逐條搬入本目錄的 `specs/`，每條標明來源
  （2026-12-15：`specs/mcp-interface/spec.md` 共 20 條，來源與差異逐條列在 design.md 的對照表：
  動詞多了 `delete`、成功回應是扁平物件、匯入與刪除工具也可解析憑證、讀取類工具預設不取 study code。
  未搬入：OpenSesame 編寫相關各條（planning form、mapping、build_experiment_from_form、`.osexp` 儲存、
  inline template、stage guide）；已由 `jatos-study` 表述的部署行為不重複。內容只有規則，沒有主機名稱與資料。）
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
- [x] 4.5c 收編時匯出檔的 study uuid 與來源不同就回報（`adopt.study_uuid_differs` 與說明），不拒絕：
  lab.js 與 jsPsych Builder 每次匯出都換 uuid（csc 同意，2026-12-28；單元測試，未動伺服器）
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
- [x] 6.1 輸入改為 study 來源目錄；閘門順序與拒絕訊息沿用（`import_jatos_study`，`tests/test_import_jatos_study.py` 47 例）
- [x] 6.1b **已轉換閘**（使用者裁定，2026-12-14）：給檔案或 check 有錯誤的來源一律在發請求前拒絕並說明如何收編；
      伺服器上無此 uuid 但有同標題 study 時拒絕，除非 `confirm_new_study=True`
- [x] 6.2 多 component study 就地更新時，來源中已不存在的線上 component 轉 inactive、結果保留、可用原 uuid 復活
      （本機 3.11.2 以真實資料實測，2026-12-14）
- [x] 6.3 規範與實作：依 uuid 配對（matched／added／deactivated）；每個沿用 component 的線上設定都保留；
      會停用線上 active component 時須 `confirm_content_change=True`
- [x] 6.4 內容量級比較改為「標題、active component 數、assets 總大小」；線上 build_id 與本地相同時不比
- [x] 6.5 就地更新後線上 `studyInput` 會整份換成 `.jas` 值（原始碼＋本機 3.11.2 實測；design D5 (b)）
- [x] 6.6a `check_jatos_study_input`：匯入前比對伺服器與來源的 studyInput，可 `write_back`（只發 GET）
- [x] 6.6b `import_jatos_study` 的 pre-flight 比對 study input，有差異須 `confirm_study_input_change=True`；
      study input 不再列入「線上設定保留」（它屬於來源）
- [x] 6.7 opensesame-mcp 延後的 25 個部署測試：行為已由 6.1 的新測試涵蓋，逐項對照見 `tests/PORTING.md`
      「Deferred tests: how they were covered」；OSWeb 專屬的（orig.osexp 比對、cycle 數、`osexp://` 資源）不搬。
      其中一項行為依 2026-12-15 的裁定反轉：匯入現在會解析憑證（對照表已註明）

## 7. 取回資料的擴充
- [x] 7.1 結果資料不假設格式：`export_jatos_result_files` 原樣寫出每筆 component result 的 data.txt，附 metadata.json 與索引
- [x] 7.2 上傳檔案：一併取回。實作用 `POST /jatos/api/v1/results`（data＋files＋metadata 同一份封存），
      不另打 `/results/files`——索引需要 metadata 才能標出 component
- [x] 7.3 索引每列標明 component id／uuid／title（`index.json`、`index.csv`）。
      `export_jatos_results` 的 CSV 欄位未動（另有實機封存測試依賴其欄位順序）

## 8. CLI（依 0.4）
- [x] 8.1 `src/jatos_mcp/cli.py`：`check`、`build`、`status`、`studies`、`url`、`batches`、`results`、
      `export-results`、`export-files`、`export-study`、`check-input`；**沒有部署指令**（測試鎖住）
- [x] 8.2 CLI 與 MCP 共用同一組函式，不各寫一份
- [x] 8.3 `results`／`export-results` 預設不取 study code（取碼會建立 StudyLink）；`--with-run-url` 才取

## 8b. 驗收衝突的處理（design D12、D13；csc 2026-12-15 裁定全部採納）
- [x] 8b.1 `identity.py`：`identity_report`（四種組合、撞號、同名、目錄名稱）、`online_component_report`、`deployer_signal`
- [x] 8b.2 `check_jatos_study_identity`（唯讀）；CLI `check-identity`
- [x] 8b.3 `import_jatos_study` pre-flight：component／batch uuid 撞號拒絕、標題不同與部署者提示、`online_dir_name`
- [x] 8b.4 `build_jatos_study(new_identity=True)`（含首次收編）；CLI `build --new-identity`
- [x] 8b.5 路徑前綴＋`/assets/javascripts/jatos.js` 於匯入前拒絕
- [x] 8b.6 收編：`/` 開頭的壓縮檔路徑、物件形式的 input、通用目錄名稱提示；`list_jatos_studies` 帶 `locked`
- [x] 8b.7 `delete_jatos_study`、`delete_jatos_component`：`JATOS_ALLOW_DELETE` 閘、零結果、fail closed、稽核
- [x] 8b.8 本機 JATOS 3.11.2 實測刪除（2026-12-15，c356d71；`JATOS_ALLOW_DELETE` 由人開啟）：
      5 個不該刪的情形（有結果、鎖定、id 與 uuid 不符）全部拒絕且零寫入；只刪掉 component 302、303 與
      study 229；結果 65／66 前後不變；稽核紀錄正確、token 遮蔽。
      繞過工具的直接匯入另確認：component uuid 撞號 → 403、不留殘餘；batch uuid 撞號 → 500 並留下孤兒資產目錄。
- [x] 8b.9 本機 JATOS 3.11.2 實測身分檢查與收編（2026-12-15，174b489）：四個 `/` 路徑範例收編零錯誤、uuid 保留。
      `check_jatos_study_identity` 對 Dot Density 與 study 232：原樣 → `update_title_differs`（建議換新身分）；
      只換 study uuid → component 與 batch 撞號；換 study 與 component → batch 撞號；`new_identity=True` → 無撞號。
      `import_jatos_study` 對兩種撞號來源都在 pre-flight 拒絕，零寫入，232 不變。
- [x] 8b.10 `new_identity=True` 之後的實際匯入（本機 JATOS 3.11.2，2026-12-15，c356d71 之後）：Dot Density 範例換新
      study／component／batch uuid，與 232、256 皆不撞號，dirName 不變；`check_jatos_study_identity` → `new_same_title`、
      零撞號；未確認的匯入被同名閘拒絕（指出 256）、零寫入；`confirm_new_study=True` → 新 study 258，單一
      `POST /study`，`online_dir_name` 為 `dot-density-metacognition_3`（JATOS 自動改名；`_2` 是先前 500 留下的孤兒）。
      以 `overwrite_study_id=258` 就地更新：uuid 與 component 不變、無新增或停用，目錄名稱維持 `_3`。232 與 256 前後相同。
- [x] 8b.11 路徑前綴檢查在真實 JATOS 上的驗證
  - [x] 前提與唯讀工具（2026-12-15，雲端容器內自架的拋棄式 JATOS 3.11.2，`jatos.urlBasePath = "/lab/"`，
        用完即停、不含任何資料）：`/assets/javascripts/jatos.js` 回 404，`/lab/assets/javascripts/jatos.js` 回 200，
        所以絕對路徑在帶前綴的伺服器上確實載不到函式庫。以 `http://127.0.0.1:9100/lab` 為 url，
        `get_jatos_status`、`list_jatos_studies`、`check_jatos_study_identity` 都正常（請求走 `/lab/jatos/api/v1/...`）。
  - [x] 部署閘開啟下的實測（2026-12-15，csc 的機器，另架的 JATOS 3.11.3，`urlBasePath` `/lab/`、全新資料庫、
        不動 9000；jatos-mcp 2909230；由本機驗證討論串執行並回報）：
        (A) 兩個頁面以 `/assets/javascripts/jatos.js` 載入：`import_jatos_study` 在任何請求之前拒絕、列出兩個檔案、
        audit reason `url-base-path`、token 已遮蔽、伺服器上 0 個 study。
        (B) 改用相對路徑 `jatos.js`：匯入為 study 1（2 個 component），study code 連結含 `/lab/`，csc 實際作答，
        結果以 list／export／result files 取回皆正確。
        (C) `overwrite_study_id=1` 就地更新：id、uuid、component 與連結不變，assets 與 studyInput 更新，第二次作答記到新的
        build_id。
        發現：assets 子資料夾裡的頁面寫 `../jatos.js` 會 404（component 一律由 `/publix/<srid>/<cuuid>/start` 提供），
        `check_jatos_study` 原本不會警告；csc 同意後已加上警告 `JATOS_JS_PARENT_PATH`（2026-12-15）。

## 9. 驗收（需要人開部署閘、本機 JATOS）
- [x] 9.1 官方範例：`check` 零錯誤 → `build` → `import`（全新）。由 9.5 的 42 個範例涵蓋（本機 JATOS 3.11.2）；
      回應皆帶 study code 連結。「連結在瀏覽器中可開啟並作答」併入 9.3
- [x] 9.2 再次 `import`（就地更新）：study id、uuid、component 不變（9.5，42 個範例）；
      既有結果不變另以真實資料確認（結果 65／66，sha256 相同）
- [x] 9.3 人工作答一次後 `export_jatos_results` 取回該筆資料
  （2026-12-15，本機 JATOS 3.11.2，12b6b09，由本機驗證討論串以唯讀工具執行並回報：Snake Game 範例
  （group study，非 OSWeb）人工作答後，`list_jatos_results` 3 筆皆 FINISHED，與 JATOS metadata 相符；
  `export_jatos_result_files` 取回 1 個 data.txt，另兩筆無資料的 component result 列在
  `component_results_without_content`；`export_jatos_results` 1 列 98 欄、`unparsed_lines` 0，獨立重新解析
  結果一致；batch、group 與 batch session 可讀。未做：兩個瀏覽器同時走完全部 component 的多人 group 流程。）
- [x] 9.4 更新 `jatos-mcp/README.md` 的狀態與用法
- [x] 9.5 泛化後的 `import_jatos_study` 已在本機 JATOS 3.11.2 實測（2026-12-15，28bc9e7）：jatos.org 46 個官方範例中
      42 個全新匯入與就地更新皆成功；4 個 `.jas` 路徑以 `/` 開頭的 zip 被 adopt 與 JATOS 一致拒絕（HTTP 400）。
      鎖定的 study 拒絕時零寫入；省略 token 可由憑證來源解析。
      注意：上游範例之間可能共用 study／component／batch uuid（Dot Density 與 Binocular Rivalry），
      全新匯入第二個時會被當成同一個 study 而觸發覆蓋閘，這是範例本身的問題，不是閘的誤判。
