# Design — add-jatos-study-toolset

每項標明狀態：**定**（使用者已裁定或沿用已驗收行為）、**提**（本提案的建議，待你確認）、**待查**（需實測）。

## D1（提）交接介面用 JATOS 自己的 `.jas`，不發明新 manifest

study 來源目錄＝`.jzip` 解開的樣子：

```
my-study/
├── my-study.jas          # JATOS 的 study 屬性檔（JSON，"version": "3"）
└── <dirName>/            # study assets：HTML、JS、CSS、媒體
    ├── index.html        # componentList[i].htmlFilePath 指向的檔案
    └── …
```

理由：

- **零轉換**：從 JATOS GUI 匯出的 study、jatos.org 的 46 個官方範例，解壓縮就是合法的來源目錄。
- **沒有第二份真相**：自訂 manifest 就得維護「自訂 → `.jas`」的對應，JATOS 改欄位時兩邊都要追。
- `.jas` 的合法性有權威依據：本 fork 的 JATOS 匯入程式（`ImportExportService`、`StudyDeserializer`、
  `*Properties.validate`）。實作直接照抄這些規則（見 `src/jatos_mcp/study_source.py` 的出處註記），
  不另依 jatos.org 的 JSON Schema——那份文件不是 JATOS 匯入時實際執行的檢查，兩者可能不同步。

代價：`.jas` 的 `studyInput`／`componentInput` 是「JSON 文字塞在字串裡」，人手編輯不舒服。
各腳本工具集產生它，不是人手寫，所以接受。

**收編原生匯出（adopt；2026-12-14 評估後加入）**：原生工具幾乎都不保留身分——lab.js、jsPsych Builder
每次匯出都換新 uuid（後者 dirName 與標題還帶版本號），OSWeb 保留 study uuid 但不寫 component uuid，
PsychoPy、SurveyJS、PsyToolkit 沒有 `.jas`，而且全部把 studyInput 寫成 `null`。所以來源目錄是長期存在、
守住身分與 studyInput 的那一份，原生匯出只是送進來的素材：`build_jatos_study(adopt_from=…)` 把匯出併入來源。

| 取自匯出 | 取自來源 |
|---|---|
| 整個 assets 目錄；每個 component 的 `htmlFilePath`、`title`、componentInput（匯出器把執行參數放這裡，如 OSWeb） | study 的 `uuid`、`title`、`dirName`、studyInput、`batchList` 與其他所有屬性；每個 component 的 `uuid`、`active`、`reloadable`、`comments` |

component 依位置配對；數量不同但與來源中 **active** 的 component 數相同時，依序與 active 的配對
（JATOS 匯出帶著先前匯入轉成 inactive 的 component，原生匯出不知道它們；本機 study 193 即 1 active＋3 inactive）；
其餘數量不同就拒絕，除非給 `component_map`（每個匯出 component 對應的來源索引，`null`＝新 component）。
來源沒有 `.jas` 時一次性建立（有 `.jas` 的匯出補齊缺的 uuid；沒有的依 `components` 或唯一的 HTML 檔），之後固定。
合併結果先在暫存區檢查，零錯誤才換入來源；舊的 `.jas` 與 assets 留在 `<source>.adopt-backup/`。
`study_title` 只在建立時使用；`title` 不取自匯出，因為 jsPsych Builder 的標題帶版本號，而標題是就地更新的內容量級比對依據。

**以 JATOS 匯出為底（seed_from；本機實測後加入）**：線上已有的 study 第一次 adopt 時，來源裡沒有線上的
component uuid，adopt 自己產生的 uuid 會讓下一次匯入新增 component、把線上那個轉 inactive（本機 JATOS 3.11.2 實測）。
所以第一次 adopt 可帶 `seed_from`＝該 study 的 JATOS 匯出（`export_jatos_study`，唯讀 `GET /studies/{id}`）：
來源以它為底（線上 uuid、component uuid、studyInput、batch），再照一般 adopt 併入原生匯出。沒帶 seed 的第一次 adopt
會在回應的 `notes` 提醒。

`dirName` 與唯一目錄名稱不同時改為**警告**：JATOS 匯入會把唯一的目錄改名為 `dirName`
（`ImportExportService.moveStudyAssetsDir`），jsPsych Builder 4.4.0 的匯出就是這樣（`experiment_0.1.0`／`experiment`）。
打包時一律寫在 `dirName/` 之下。

同一個 study 只能有一個部署者：OSWeb 的「Publish to JATOS」與本工具集的部署不可交替使用（前者會覆蓋 studyInput、
`endRedirectUrl` 並換掉 component）。這條屬部署規範，於步驟 4 寫入。

## D2（定，沿用）身分寫在來源裡，打包時不臨時產生

`.jas` 的 `data.uuid` 與每個 component 的 `uuid` 是必填。缺任何一個，`check_jatos_study` 報錯、
`import_jatos_study` 在**任何網路請求之前**拒絕。

沿用 `jatos-pipeline`「A generated experiment carries an explicit, rebuild-stable study identity」的理由：
只存在於某次部署記憶體中的身分，下次部署、換一台機器就不同，覆蓋閘永遠對不上。
component 缺 uuid 更糟：每次匯入都新建 component、舊的轉 inactive，作答中受試者的後續資料被 403 拒收。

與現況的差別只有存放處：`.osexp` 的 `set jatos_uuid` → `.jas` 的 `data.uuid`。
`opensesame-osweb-mcp` 目前用 `_derived_component_uuid(study_uuid)` 由 study uuid 推導 component uuid；
多 component 之後推導不再唯一，所以改為明寫。

## D3（提）`check_jatos_study` 分「錯誤」與「警告」兩級，接線檢查是警告

| 級別 | 檢查 | 為什麼是這一級 |
|---|---|---|
| 錯誤 | `.jas` 恰好一份、可解析、通過 JATOS 匯入程式的檢查（version、標題、`dirName`、`htmlFilePath` 樣式、JSON 輸入、worker type） | JATOS 會拒收 |
| 錯誤 | 頂層恰好一個目錄（JATOS：多於一個即拒收）；assets 內無 symlink | 拒收；打包會把來源外的內容帶進去 |
| 錯誤 | study 與每個 component 都有 uuid，且 component uuid 不重複 | D2 |
| 錯誤 | 每個 `htmlFilePath` 在 `<dirName>/` 內存在，且不跳出該目錄 | 上線即 404；路徑穿越 |
| 錯誤 | `<dirName>` 與目錄實際名稱一致 | JATOS 以它命名 assets 目錄 |
| 警告 | component 的 HTML 沒有載入 `jatos.js` | 可能由 builder 在執行期注入 |
| 警告 | 整個 assets 找不到任何送出結果的呼叫 | 靜態掃描看不穿框架的包裝 |
| 警告 | 整個 assets 找不到結束或跳轉的呼叫 | 同上 |
| 警告 | 以絕對路徑或 `http://` 載入資源 | 換伺服器就壞；HTTPS 頁面的混合內容 |

接線檢查只能是警告：lab.js、OSWeb、PsychoJS 都把 `jatos.*` 呼叫包在自己的函式庫裡，
字面上搜不到不代表沒接。**靜態警告不是執行期驗證**——真的跑一次、看資料有沒有進來，
是各腳本工具集「測試」的工作（範圍第 2 點）。

**誤報修正（2026-12-14，依「Evaluate open design rulings against native tools」的評估）**：官方文件只給建議接法、
沒有硬規則，而官方範例本身就有三種偏離，全部不得觸發警告——
執行期載入 `jatos.js`（PsychoPy 範例 `jQuery.getScript("jatos.js")`；規則：任何資產中出現指向 `jatos.js` 的字串常值）、
以別名呼叫（Ouvrai 範例 `jatosApi = window.jatos`；規則：先收集 `x = jatos`／`x = window.jatos` 的別名再比對呼叫）、
JATOS 自己的絕對路徑 `/assets/javascripts/jatos.js`（OSWeb 匯出；規則：任何結尾為 `jatos.js` 的 src 都算接上，也不算絕對路徑）。
修正後 27 個官方範例剩下的警告全是真實的可攜性問題（見 `evidence-build-check.md`）。

要掃描的呼叫（來源：jatos.org「jatos.js Reference」）：
送結果 `submitResultData`、`appendResultData`、`uploadResultFile`，以及可帶資料的
`startNextComponent`、`startComponent*`、`endStudy*`；結束 `endStudy`、`endStudyAndRedirect`、
`endStudyWithoutRedirect`、`startNextComponent`、`startLastComponent`、`abortStudy*`。

## D4（定，沿用）部署行為原封搬移

`import_jatos_study` 的閘門與就地更新，逐條沿用 `opensesame-osweb-mcp` 已驗收的行為，**不重新設計**：

- 部署閘 `JATOS_ALLOW_DEPLOY`（server 啟動時讀取，只能由人開）。
- 覆蓋閘：明示 `overwrite_study_id` 且須與伺服器上同 uuid 的 study id 相符。
- 就地更新，**更新過程**永不 DELETE；不使用 `keepProperties`／`keepAssets`。
  （獨立的刪除工具只刪沒有結果的 study 或 component，見 D13。）
- 線上設定（`endRedirectUrl`、`studyEntryMsg`、component `reloadable` 等）寫進 `.jas` 由 JATOS 匯入時套用。
- 內容量級再確認 `confirm_content_change`；鎖定的 study 在 pre-flight 拒絕。
- URL 正規化、錯誤 body 透傳、稽核紀錄、憑證不進任何輸出。

需要泛化的只有兩處：

1. **多 component 的配對與保留**（待查）：現況 `_jatos_choose_component` 只挑一個 component。
   多 component 時要逐一以 uuid 配對；來源中不存在的線上 component 會被 JATOS 如何處理
   （刪除？轉 inactive？）必須在本機 JATOS 實測後才能寫規範。
2. **內容量級比較的指標**：現況比「標題、cycle 總數、pool 總大小」，後兩者是 OpenSesame 概念。
   泛化為「標題、component 數、assets 總大小」。

## D5（提，待查）`build_id` 寫進 `studyInput` 的保留鍵

現況把 `set build_id "<12 碼>"` 注入 OpenSesame 腳本、由 logger 逐列記錄。
它要解決的問題與類型無關：更新前開始作答的人跑舊版、資料寫進同一個 component，只能靠它區分。

泛化後本工具集**無法**替任意腳本逐列記錄，能做的是：

- 打包時算出 `build_id`（assets ＋ `.jas` 的內容雜湊，12 碼），寫進 `studyInput` 的保留鍵
  `jatos_mcp_build_id`，腳本以 `jatos.studyInput.jatos_mcp_build_id` 讀取。
- `check_jatos_study` 在 assets 中找不到這個鍵名時給**警告**。
- **把它寫進每一筆結果是各腳本工具集的責任**，本工具集只供應值並回報。

(a) 已決（實作）：空字串或 `null` 視為 `{}`；是陣列或純量時 `build_jatos_study` **拒絕**並說明，
不替 study 改寫它的輸入。舊版匯出用別名 `jsonData`，就寫在同一個鍵；同時存在的空別名會被移除
（Jackson 依文件順序套用別名，留著會把值蓋成 null）。計算 `build_id` 時先剔除舊的 `build_id`，
所以解開一個已打包的 `.jzip` 再打包，`build_id` 與 SHA-256 都不變。
(b) 已證實（JATOS 原始碼 `StudyService.updateStudyCommon`；本機 JATOS 3.11.2 實測，2026-12-14）：
覆蓋匯入會把線上 studyInput 整份換成 `.jas` 的值。所以 studyInput 歸來源所有，匯入前要比對：
`check_jatos_study_input`（只發 GET）列出伺服器與來源的差異（忽略保留鍵，`null`／`""`／`{}` 視為空），
`write_back=True` 把伺服器值寫回來源；`import_jatos_study` 的 pre-flight 呼叫它，有差異需明示確認（tasks 6.6）。

不放 result metadata 的理由沿用既有裁定：只有 FINISHED 的結果才有完整 context。

## D6（定）CLI 先只做唯讀與本機指令，部署只走 MCP

**使用者同意（2026-12-14）。**

MCP 的部署閘之所以是硬閘，是因為環境變數在 **server 啟動時**由 host 帶入，agent 動不到。
CLI 沒有這個性質：有 shell 的 agent 可以在同一行設好環境變數再呼叫。
把同一個環境變數搬到 CLI，得到的是一道看起來一樣、實際上 agent 自己能開的閘。

建議 CLI 第一版只提供 `build`、`check`、`status`、`studies`、`url`、`batches`、`results`（探索與匯出），
**不提供 `import`**。人要從命令列部署時，再另外設計一道 agent 開不了的確認
（例如要求互動式終端輸入 study 標題），不在本 change 內。

## D7（定，沿用）batch、batch session、group session 維持唯讀

JATOS 1.1.0 可經 REST 完整讀寫 batch 與 session；不提供寫入工具是政策，不是限制。
泛化後這條更重要：條件分派（batch session）與多人研究（group session）是**受試者執行期正在讀寫的狀態**，
工具從外面改它等於改正在進行的實驗。

本工具集對 `groupStudy: true` 的 study 照常打包、檢查、部署、取回資料；
新增唯讀的 group 探索（`GET /batches/{id}/groups`）是否需要，留到有實際多人研究時再開 change。

## D8（定）授權：Apache-2.0

**裁定（使用者，2026-12-14）：比照 JATOS parent repo，採 Apache-2.0。** 搬來的程式碼由著作權人另行授權。
以下為裁定前的分析，留作紀錄。

- `opensesame-mcp/pyproject.toml`：`license = "GPL-3.0-or-later"`。
- 本 fork 的 `LICENSE`：Apache-2.0（JATOS）。

`jatos-mcp/` 是獨立目錄、不與 JATOS 連結，所以它可以有自己的授權檔。可行的兩條路：

| 作法 | 條件 | 後果 |
|---|---|---|
| `jatos-mcp/` 採 GPL-3.0-or-later，目錄內自帶 `LICENSE` | 無 | 與 `opensesame-mcp` 一致，程式可直接搬；與 JATOS 本體同 repo 不同授權，需在 README 標明 |
| `jatos-mcp/` 採 Apache-2.0 | 搬過來的程式碼的著作權人（你）同意以 Apache-2.0 另行授權 | 與 JATOS 一致，日後若想回饋上游較單純 |

搬移的那一半不匯入 `libopensesame`（GPL），所以技術上兩條路都走得通；這是著作權人的選擇，不是我能代決的。

## D9（提）搬移時測試一併搬，行為以測試鎖住

`opensesame-mcp/tests/` 中針對 JATOS client 的測試隨程式一起複製，先求在新套件內全綠，再開始泛化。
順序固定為「原樣搬 → 測試綠 → 泛化」，避免搬移與改行為混在同一個 commit 裡無法分辨。

新增模組的匯入採「套件相對匯入＋`except ImportError` 的絕對匯入」兩種並存
（`opensesame-osweb-mcp` 的 BUG-019：以腳本啟動 server 時 `__package__` 為空）。
`pyproject.toml` 維持全 ASCII。

## D10（定）部署只收已轉換的來源；同標題新 uuid 須確認

**使用者裁定（2026-12-14）：匯入前需要確認待匯入的腳本已經轉換。**

「已轉換」在工具裡落成三道檢查，前兩道不發任何請求：

1. 輸入必須是**目錄**。給 `.jzip` 或其他檔案一律拒絕——原生匯出就是以檔案形式存在的。
2. 目錄必須通過 `check_jatos_study`（零錯誤）。OSWeb 的原生匯出沒有 component uuid，會在這裡被擋。
3. lab.js 與 jsPsych Builder 的原生匯出解開後**通過得了**前兩道（它們帶著完整但每次都換新的 uuid）。
   能辨認它們的訊號在伺服器上：uuid 查無此 study、標題卻已存在。此時拒絕，除非 `confirm_new_study=True`。

第 3 道擋不住「標題也改了的重新匯出」；那種情況會新建一個 study，與原生工具自己的行為相同，沒有變糟。
來源目錄裡不寫「已轉換」標記檔：標記可以被複製，而身分是否穩定只有對照伺服器才知道。

## D11（定）就地更新的 component 與 study input

- component 以 uuid 配對，不再要求「恰好一個 active component」。會**停用線上 active component** 時歸入
  `confirm_content_change`（作答中受試者後續送往該 component 的資料會被拒收）；新增 component 不需確認。
- 「線上設定保留」清單拿掉 `studyInput`：它屬於來源（D5）。伺服器與來源不同時須
  `confirm_study_input_change=True`，或先以 `check_jatos_study_input(write_back=True)` 寫回來源。
- 保留值寫進**打包後**的 `.jas`（`build_source(jas_overrides=…)`），在 build_id 算完之後套用：
  build_id 只由來源決定，不隨目標伺服器上的設定而變；來源檔不被匯入修改。
- 量級指標改為與類型無關的三項（標題、active component 數、assets 總大小，後者讀
  `GET /studies/{id}/assets/structure?flatten=true`）；線上 `jatos_mcp_build_id` 與本地相同時視為相同、不比。

## D12 身分對照：兩個方向併成一份報告（2026-12-15，csc 裁定採納）

來源：本機驗收（46 個官方範例）與「D1／D3／D5 對照原生工具」評估的交互參照。
文件：https://claude.ai/artifact/AgrsL2W3AYRjPso7Xzj3Xj

JATOS 匯入時對三種 uuid 的處理不一致（`ImportExportService`、資料模型）：
study uuid 相同＝同一個 study，直接覆蓋；component uuid 屬於別的 study＝上傳後 403
（`checkForExistingComponents`）；batch uuid 重複時 JATOS 不做事前檢查，全新匯入會撞上資料庫唯一索引 `BATCH(UUID)` 而回 500；交易回復，
但已搬入的資產目錄會留在伺服器磁碟上成為孤兒（實體模型上看不到這個唯一限制，是實測才知道的）。
原生匯出器的問題方向相反（同一個 study 每次匯出換 uuid，D1）。兩者併成四種組合：

| | 伺服器上有相同 uuid | 沒有 |
|---|---|---|
| 其實是同一個 study | `update`：就地更新 | `new_same_title`：原生重匯出，改用收編＋`seed_from` |
| 其實是不同 study | `update_title_differs` 或 component／batch 撞號：換新身分 | `new`：全新匯入 |

- **A2** `check_jatos_study_identity`（唯讀，只發 GET、不取碼）回報組合、撞號、同名 study、資產目錄名稱是否
  已被使用；study 在線上時另回報鎖定狀態、每個線上 component 的結果筆數與處置建議、部署者訊號。
  邏輯在 `identity.py`（純函式），匯入的 pre-flight 用同一份。只比對該 token 使用者可見的 study。
- **A1** `import_jatos_study` 在上傳前拒絕：component uuid 屬於別的 study（任何情況）；
  batch uuid 屬於別的 study（僅全新匯入；就地更新不動線上 batch）。標題不同的覆蓋在拒絕訊息中指出可能是共用 uuid。
- **A3** `build_jatos_study(new_identity=True)`：把來源 `.jas` 的 study、component、batch uuid 全部換新並**寫回來源**
  （舊 `.jas` 留在 `<source>.identity-backup/`）。這是收編「缺 uuid 時產生一次並寫回來源」既有規則的延伸，
  不是 D2 的例外：仍然只在明確要求時產生、產生後固定、從不只寫進產出的 jzip。
  可與 `adopt_from` 併用於首次收編；不可與 `seed_from` 併用（種子的用途正是沿用線上身分）。
- **G** 部署者訊號：線上 study input 沒有 `jatos_mcp_build_id`，或線上有來源沒有的啟用中 component 時，
  報告與匯入訊息標示「上次部署可能不是出自本工具」。只是提示，不是閘（第一次由本工具部署前本來就沒有 build id）。
- **H** 目標伺服器網址帶路徑前綴（`jatos.urlBasePath`）而資產以 `/assets/javascripts/jatos.js` 載入函式庫時，
  於任何網路請求前拒絕（D3 評估已建議，此前未實作）。
- **B／E／F** 收編時：項目名稱以 `/` 開頭的壓縮檔視為相對路徑（JATOS 自己會以 400 拒收；`..` 與磁碟代號照舊拒絕）；
  物件形式的 study／component input 轉成等價 JSON 文字（之後照 D5 處理）；通用的資產目錄名稱給提示。
  匯入回應帶 `online_dir_name`（名稱已被使用時 JATOS 會自動加後綴）。
- **C** `list_jatos_studies` 帶 `locked`。

本機 JATOS 3.11.2 實測（2026-12-15，繞過工具直接匯入）：component uuid 撞號 → 403，訊息清楚，不留殘餘；
只有 batch uuid 撞號 → 500（唯一索引 23505），交易回復，但留下孤兒資產目錄
`study_assets_root/dot-density-metacognition_2`；`/` 路徑的匯入失敗也會留下 `JatosImport_*` 暫存目錄。
所以 batch uuid 的事前拒絕是必要的：工具在上傳前擋下，伺服器上才不會留下東西。

## D13 刪除原則：只刪沒有結果的 study 或 component（2026-12-15，csc 裁定）

原則由「永不 DELETE」調整為「只刪沒有結果的 study 或 component」。更新仍是就地更新，從不先刪再匯。

- 工具 `delete_jatos_study`、`delete_jatos_component`（動詞清單加入 `delete`）。CLI 不提供刪除指令（理由同 D6）。
- 獨立的人開能力閘 `JATOS_ALLOW_DELETE`，與 `JATOS_ALLOW_DEPLOY` 互不代替；agent 不得自行開啟。
- 明示目標且須互相印證：study 要 `study_id`＋`study_uuid`；component 要 `study_id`＋`component_id`＋`component_uuid`。
- 「沒有結果」在 DELETE 前一刻由伺服器讀取：study＝零筆 study result（任何狀態、任何 batch）；
  component＝零筆 component result。**讀不到或讀不懂就拒絕**（fail closed）。
- 鎖定的 study（及其 component）拒絕；啟用中的 component 另需 `confirm_active=True`。
- 每次刪除與拒絕都寫稽核；刪除後讀回確認已不存在。
- 已知限制：筆數檢查與 DELETE 之間開始作答的受試者看不到，所以不要刪連結仍在流通的 study。
- batch 與 batch session 仍無任何寫入或刪除工具（D7 不變）。

## The `mcp-interface` delta (task 3.6)

The requirements in `specs/mcp-interface/spec.md` are the script-type-agnostic part of the `mcp-interface` specification of
`opensesame-osweb-mcp`, restated for this toolset's tool names (task 3.6). Each one ends with a **Source**
line naming the requirement it was carried over from, and says where this toolset deliberately differs.
Requirements of that specification that concern OpenSesame authoring (planning form, mapping table,
experiment build, `.osexp` saving, inline templates, stage guide) are not carried over: they belong to the
per-type toolset. Deployment behaviour that `jatos-study` already states (in-place update, component pairing,
study input, large content change, locked study) is not repeated here.

Sources, requirement by requirement (names on the right are requirements of `opensesame-osweb-mcp`'s
`mcp-interface`):

| Requirement here | Source | Where this toolset differs |
|---|---|---|
| Tool names are verb_noun from an allowed verb set | `mcp-interface` "Tool naming is verb_noun from the allowed verb set" | `delete` was added for `delete_jatos_study` and `delete_jatos_component` (owner's ruling, 2026-12-15; design D13). |
| A successful call returns one structured object | `mcp-interface` "Success response shape" | that requirement words the shape as `{content:[{type:"text",text}], data:{}}`. The JATOS tools carried over from `opensesame-osweb-mcp` return a flat object, and the tools added here follow them; this requirement records the shape as it is. |
| A tool handler never throws | `mcp-interface` "Error response shape — never throw" | none |
| Every tool that talks to JATOS returns the JATOS fields | `mcp-interface` "JATOS tool response fields" and "JATOS results tools carry the JATOS response fields" | stated for tools that act on one study; `list_jatos_studies` returns a bare list, as it does in `opensesame-osweb-mcp` (carried over unchanged) |
| A side effect is gated by a precondition inside the handler | `mcp-interface` "Side-effecting tools are gated by deterministic server-side preconditions" | the separate deletion capability is this toolset's (design D13). |
| The absence of an endpoint is never a gate | `mcp-interface` "The absence of an endpoint is never a gate" | none |
| Batch and session writes are excluded by policy | `mcp-interface` "Batch mutation is excluded by policy, not by the API surface" | See also `jatos-study` "Batch, batch-session and group-session state is read-only". |
| A token need not enter the conversation and never reaches any output | `mcp-interface` "Credentials are runtime-supplied and never agent-readable" and "A resolved credential never reaches any output" | in `opensesame-osweb-mcp` only read-only tools resolve a credential. Here `import_jatos_study` and the delete tools resolve one as well (owner's ruling, 2026-12-15), always after their capability gate, which a resolved credential never replaces. |
| Credential failures are distinguishable | `mcp-interface` "Credential resolution failures are distinguishable" | none |
| Token validity is not inferred from an administrator-only endpoint | `mcp-interface` "JATOS REST quirks honored at the pinned API version" | none |
| An overwrite or a delete requires an explicit target | `mcp-interface` "Deletes require an explicit, non-inferred target" and "Study deletion uses the plural studies endpoint" | this toolset has delete tools, limited to a study or component with no results (`jatos-study` "Only a study or component without results can be deleted"). |
| Remote state-changing calls are audit-logged | `mcp-interface` "Remote state-changing calls are audit-logged" and "An authorized in-place update is audit-logged with what it kept" | the record also carries `credential_from` (argument, file, env or none) and the delete tools' events. |
| A participant link is a study-code link for the batch described | `mcp-interface` "Participant run_url is a study-code link" | none |
| Reading does not request a study code, and a deliberate null says so | `mcp-interface` "Batches and their active worker types are discoverable" and "A deliberately absent run_url says so" | here the rule also covers `list_jatos_results` and `export_jatos_results`, which take `with_run_url` (default false). |
| Batches and their active worker types are discoverable | `mcp-interface` "Batches and their active worker types are discoverable" | none |
| Result selectors are sent singly and checked by the tool | `mcp-interface` "JATOS result selectors are unioned, not intersected" | none |
| The running server's build is inspectable | `mcp-interface` "The running server's build is inspectable" | none |
| The server works under the launch method its configuration uses | `mcp-interface` "The server runs under the launch method its own configuration uses" | none |
| Read-only context is a resource, and a workflow is a prompt | `mcp-interface` "Read-only context is exposed as Resources", "Resource URIs use a documented scheme and mime type", "Guided workflows are exposed as Prompts", "A results-download workflow is exposed as a Prompt" | none |
| Loopback spellings name the same server | `mcp-interface` "Credential resolution failures are distinguishable" | none |

The reasons for the `jatos-study` requirements are in `rationale.md`. Requirement text is kept under
500 characters so that `openspec validate --strict` passes (task 1.3).
