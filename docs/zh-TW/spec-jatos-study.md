# jatos-study（delta — add-jatos-study-toolset）

> [`openspec/changes/add-jatos-study-toolset/specs/jatos-study/spec.md`](../../openspec/changes/add-jatos-study-toolset/specs/jatos-study/spec.md)
> 的中文譯本。以原文為準，兩者不一致時依原文。原文的「SHALL」譯為「必須」、「SHALL NOT」譯為「不得」、「MAY」譯為「可」；
> 情境的 WHEN／THEN／AND 譯為「當／則／且」。

## 新增的要求（ADDED Requirements）

### 要求：工具集與腳本類型無關，止於部署層

工具集必須適用於任何 JATOS study，不論其 component 如何寫成，且必須只做四件事：打包 study、靜態檢查、
部署到 JATOS、取回結果。

工具集不得產生 study 腳本，也不得執行 study 來測試其任務邏輯。

#### 情境：沒有工具依賴任何編寫框架

- 當檢視套件宣告的依賴
- 則其中不得包含 `opensesame-core`、`opensesame-extension-osweb` 或任何其他編寫框架

#### 情境：沒有工具執行 study

- 當檢視工具集的工具清單
- 則不得有任何工具啟動瀏覽器或執行 component 的腳本

### 要求：study 來源目錄就是解開的 JATOS study 封存檔

**study 來源目錄**必須由恰好一份 JAS 檔（`*.jas`，JSON，schema `"version": "3"`）與恰好一個 study assets
目錄組成，該目錄通常以 JAS 檔的 `data.dirName` 命名。這就是 `.jzip` 解開後的樣子。

#### 情境：官方範例是合法的來源目錄

- 當把一個 JATOS 官方範例封存檔解開到空目錄
- 則該目錄必須不經修改即被接受為 study 來源目錄

#### 情境：兩份 JAS 檔會被拒絕

- 當目錄中有一份以上的 `*.jas` 檔
- 則 `check_jatos_study` 必須回報一個錯誤，並指名這兩份檔案

### 要求：名稱不同的單一 assets 目錄打包在 dirName 之下

study 來源中唯一的目錄名稱與 `data.dirName` 不同時，來源仍必須是合法的：`check_jatos_study` 必須給警告，
`build_jatos_study` 必須把該目錄打包在 `data.dirName` 之下。

#### 情境：名稱不同的單一 assets 目錄是警告

- 當 JAS 檔的 `data.dirName` 是 `abc`，而唯一的子目錄名為 `xyz`
- 則 `check_jatos_study` 必須回報一個寫出兩個名稱的警告，且沒有錯誤
- 且 `build_jatos_study` 必須把 assets 寫在封存檔的 `abc/` 之下

### 要求：study 與 component 的身分由來源攜帶，打包時從不產生

JAS 檔必須帶有 study 的 `data.uuid`，以及 `data.componentList` 每個項目的 `uuid`，且同一 study 內的
component uuid 必須互不相同。`build_jatos_study` 與 `import_jatos_study` 在打包或部署時不得產生缺少的身分。
唯一的例外是收編（見下），它會一次性建立缺少的身分並寫入來源目錄，之後固定不變。

#### 情境：匯入在發出任何請求前拒絕沒有身分的 study

- 當 `import_jatos_study` 拿到的來源目錄，其 JAS 檔沒有 `data.uuid`
- 則它必須在不發出任何網路請求的情況下拒絕
- 且拒絕訊息必須指名缺少的欄位及其所屬檔案

#### 情境：沒有 uuid 的 component 是錯誤

- 當 `data.componentList` 有一個項目沒有 `uuid`
- 則 `check_jatos_study` 必須回報錯誤，並指名該 component 的標題

#### 情境：重複的 component uuid 是錯誤

- 當 `data.componentList` 有兩個項目共用同一個 `uuid`
- 則 `check_jatos_study` 必須回報錯誤，並指名這兩個 component

### 要求：原生匯出收編進來源，由來源保有身分與 study input

`build_jatos_study` 必須接受明示的 `adopt_from` 參數，指向一份原生匯出（`.jzip` 或目錄，有無 JAS 檔皆可），
並把它併入 study 來源目錄。匯出提供 assets，以及每個 component 的 `htmlFilePath`、`title` 與 component input。
來源保有所有 study 屬性，以及每個 component 的 `uuid`、`active`、`reloadable` 與 `comments`。
來源必須只在合併後的 study 沒有錯誤時才被改動。

#### 情境：重新匯出保留 study 的身分

- 當來源持有 study uuid S 與 component uuid C，而收編一份帶全新 uuid 的匯出
- 則來源必須仍持有 S 與 C
- 且其 assets 與 component 頁面必須是匯出的那一份

#### 情境：study input 在收編後仍保留

- 當來源的 study input 是 `{"conditions":["a","b"]}`，而匯出的是 null
- 則收編後來源的 study input 必須是 `{"conditions":["a","b"]}`

### 要求：匯出檔的 study uuid 與來源不同時，收編會回報

匯出檔帶有的 study uuid 不是來源的 uuid 時，收編必須成功，必須把 `study_uuid_differs` 設為 true，並必須附上一則
列出兩邊 uuid 與標題的說明。來源會保留自己的 uuid 與標題，所以匯入的各道閘無法察覺收編的是另一個 study 的匯出。

#### 情境：收編了另一個 study 的匯出

- 當來源持有 study uuid S、標題「A」，而收編一份 study uuid 為 T、標題「B」的匯出
- 則結果必須回報 `study_uuid_differs: true`，並附上列出 S、「A」、T 與「B」的說明

#### 情境：收編同一個 study 的匯出

- 當匯出檔的 study uuid 就是來源的 uuid
- 則結果必須回報 `study_uuid_differs: false`，且沒有這則說明

### 要求：收編依位置或明示對應配對 component

收編必須依位置配對匯出與來源的 component。數量不同、但匯出的數量等於來源中 active component 的數量時，
必須依序與 active 的配對。其他情況下，除非呼叫者提供明示的對應，否則必須拒絕收編。

#### 情境：component 數量改變需要對應

- 當匯出有兩個 component、來源有一個，且未給對應
- 則收編必須被拒絕，來源必須保持不變

### 要求：收編一次性建立缺少的 study 檔

來源目錄沒有 JAS 檔時，收編必須一次性建立它：從匯出的 JAS 檔並補上缺少的 uuid；匯出沒有 JAS 檔時，
則依呼叫者指名的 component（或其唯一的 HTML 檔）建立。以此方式建立的身分寫入來源，之後不得重新產生。

#### 情境：OSWeb 匯出只取得一次 component uuid

- 當把一份沒有 component uuid 的匯出收編進空目錄，之後再收編一份較新的匯出
- 則第一次收編必須把一個 component uuid 寫入來源
- 且第二次收編必須保留該 uuid，同時採用新的 `htmlFilePath`

### 要求：線上 study 的第一次收編以其 JATOS 匯出為底

study 已在 JATOS 伺服器上時，第一次收編必須接受 `seed_from`：該 study 的 JATOS 匯出（`export_jatos_study`，
唯讀的 `GET /jatos/api/v1/studies/{id}`）。來源必須以該匯出為起點，帶著線上的 study uuid、component uuid、
study input 與 batch，再像之後的任何一次收編一樣併入原生匯出。沒有 seed 時，第一次收編的回應必須說明
已在線上的 study 需要它。

#### 情境：以 seed 進行的第一次收編保留線上 component

- 當線上 study 的 component uuid 為 C，並以 `seed_from` 設為該 study 的 JATOS 匯出，收編一份沒有
  component uuid 的 OSWeb 匯出
- 則來源必須持有 component uuid C，並帶匯出的 `htmlFilePath`
- 且來源的 study input 必須是線上的那一份

### 要求：study input 歸來源所有，與伺服器的差異在匯入前顯示

`check_jatos_study_input` 必須比較伺服器上與來源的 study input，忽略 `jatos_mcp_build_id`，並把 `null`、`""`
與 `{}` 視為空，且只能發 GET 請求。兩者不同時必須列出差異，且除非設定 `write_back`，否則必須不動來源；
設定 `write_back` 時，必須把伺服器的值（不含 build 識別碼）複製進來源的 JAS 檔。

#### 情境：線上修改會被回報

- 當伺服器的 study input 是 `{"n":5}`，來源的是 `{"n":3}`
- 則結果必須回報 `same: false`，並把 `n` 列為已變更
- 且來源必須保持不變

#### 情境：寫回之後兩者相同

- 當以 `write_back` 執行同樣的比較，再不帶它執行一次
- 則第二次必須回報 `same: true`

### 要求：打包是決定性的，除 build 識別碼外不改任何東西

`build_jatos_study` 必須從 study 來源目錄產生 `.jzip`。同一來源打包兩次，必須得到位元組相同的封存檔。
除了下文定義的 build 識別碼，打包後的 JAS 檔與 assets 必須與來源相同。

一個會悄悄改寫 study 的打包步驟，會讓本工具集又回頭去理解各種腳本類型。決定性讓部署紀錄能精確說明送出了哪份內容。

#### 情境：重複打包位元組相同

- 當對未改動的來源目錄執行兩次 `build_jatos_study`
- 則兩份封存檔必須有相同的 SHA-256

#### 情境：解開再打包保留內容

- 當一份封存檔被解開、以 `build_jatos_study` 打包、再解開
- 則每個 asset 檔必須與原本位元組相同
- 且 JAS 檔之間只能差在 build 識別碼

### 要求：每個封裝都帶有 study 讀得到的 build 識別碼

`build_jatos_study` 必須依 JAS 檔與 assets 的內容計算 build 識別碼，並在保留的 study input 鍵
`jatos_mcp_build_id` 之下提供給執行中的 study。工具回應必須回傳同一個識別碼。沒有任何 asset 引用這個鍵時，
`check_jatos_study` 必須給警告。

#### 情境：識別碼隨內容改變

- 當一個 asset 檔改動一個位元組
- 則 build 識別碼必須改變

#### 情境：從不讀取識別碼的 study 會收到警告

- 當 assets 目錄中沒有任何檔案含有 `jatos_mcp_build_id`
- 則 `check_jatos_study` 必須回報警告，而不是錯誤

### 要求：寫入 build 識別碼時不改寫 study input

識別碼必須寫進 study input 中 JAS 檔原本使用的別名（`studyInput`，舊版匯出為 `jsonData`）。既有 study input
是 JSON 文字但不是物件時，`build_jatos_study` 必須拒絕並說明，而不是改寫 study 的輸入。計算識別碼時必須先移除
任何先前的識別碼，因此打包一份解開的封裝會得到相同的識別碼。

#### 情境：不是物件的 study input 會被拒絕

- 當 JAS 檔的 study input 是 JSON 文字 `[1,2,3]`
- 則 `build_jatos_study` 必須拒絕，且不寫出封存檔
- 且拒絕訊息必須指名 `jatos_mcp_build_id`

#### 情境：重新打包一份封裝保留其識別碼

- 當 `build_jatos_study` 產生的封存檔被解開後再打包
- 則 build 識別碼與封存檔的 SHA-256 必須不變

### 要求：靜態檢查把 JATOS 會拒收的與靜態看不出的分開

`check_jatos_study` 必須以兩份清單分別回傳 `errors` 與 `warnings`，並且恰好在 `errors` 為空時回報 `ok: true`。

#### 情境：官方範例通過且沒有錯誤

- 當對一個解開的官方範例 study 執行 `check_jatos_study`
- 則 `errors` 必須為空

### 要求：錯誤涵蓋 JATOS 匯入程式會拒收的內容

`check_jatos_study` 必須把下列回報為錯誤：JAS 檔缺少、重複或無法解析；違反 JATOS 匯入程式自己套用的規則
（支援的 `version`；標題存在、至多 255 字元且不含 HTML；合法的 `dirName`；`htmlFilePath` 符合 JATOS 的路徑樣式；
study、component 與 batch input 為 JSON 文字；已知的 worker type）；身分缺少或重複。

#### 情境：不支援的版本是錯誤

- 當 JAS 檔的 `version` 是 JATOS 匯入程式不接受的值
- 則 `errors` 必須回報它，且 `ok` 必須為 `false`

### 要求：錯誤涵蓋上線後會壞掉的目錄配置

`check_jatos_study` 必須把下列回報為錯誤：component 的 `htmlFilePath` 在 assets 目錄中不存在，或解析後落在
目錄之外；沒有名為 `data.dirName` 的目錄、而頂層又不是恰好一個目錄；頂層目錄超過一個；assets 中有符號連結。

#### 情境：缺少的 component 檔是錯誤

- 當 component 的 `htmlFilePath` 指向 assets 目錄中不存在的檔案
- 則 `errors` 必須指名該 component 與缺少的路徑

#### 情境：跳出 assets 目錄的路徑是錯誤

- 當 component 的 `htmlFilePath` 是 `../other/index.html`
- 則 `errors` 必須回報它，且 `ok` 必須為 `false`

### 要求：靜態掃描無法判定的接線是警告

警告必須涵蓋靜態掃描無法判定的 `jatos.js` 接線：component 的 HTML 沒有以 script 元素載入 `jatos.js`，
也沒有任何 asset 在執行期載入它；沒有任何 asset 呼叫送出結果資料或上傳結果檔的函式；沒有任何 asset 呼叫結束
study 或啟動另一個 component 的函式；有 asset 以絕對路徑或純 `http://` 載入；JATOS 函式庫以往上一層的路徑
（`../jatos.js`）載入。

#### 情境：往上一層的函式庫路徑是警告

- 當 component 的 HTML 載入 `../jatos.js`
- 則 `warnings` 必須指名該檔案，並說明應寫成 `jatos.js`

#### 情境：缺少接線是警告

- 當 component 的 HTML 完全沒有提到 `jatos.js`
- 則 `warnings` 必須指名該 component，且 `ok` 必須仍為 `true`

### 要求：官方範例可正常運作的接線不給警告

掃描不得對官方 JATOS 範例使用、且可正常運作的接線給警告：在執行期載入 `jatos.js`（以字串常值指名，例如
`jQuery.getScript("jatos.js")`）；透過由 `jatos` 或 `window.jatos` 指派的變數呼叫；以及 JATOS 自己的絕對路徑
`/assets/javascripts/jatos.js`。

#### 情境：執行期載入的 jatos.js 不給警告

- 當 component 的 HTML 沒有 `jatos.js` 的 script 元素，而某個 asset 呼叫 `jQuery.getScript("jatos.js")`
- 則 `warnings` 不得包含該 component 缺少 `jatos.js` 的警告

#### 情境：透過別名的呼叫也算數

- 當某個 asset 指派 `api = window.jatos`，並呼叫 `api.submitResultData(...)` 與 `api.endStudy()`
- 則 `warnings` 不得回報缺少送出或結束的呼叫

### 要求：部署保留 OpenSesame client 的每一道閘

`import_jatos_study` 必須以與 `opensesame-osweb-mcp` 的 `jatos_import_study` 相同的順序與 fail-closed 行為執行：
由人開啟的部署能力閘；身分閘；覆蓋閘，要求明示且與伺服器上同 uuid study 相符的 `overwrite_study_id`；
在匯入前拒絕鎖定的 study；內容量級大幅改變時的第二次明示確認。覆蓋既有 study 必須是就地更新，且不得發出 DELETE。

#### 情境：部署閘關閉時在打包前就拒絕

- 當 server 啟動環境中的 `JATOS_ALLOW_DEPLOY` 不是 `1` 或 `true`
- 則 `import_jatos_study` 必須拒絕，不建立 `.jzip`，也不發任何網路請求

#### 情境：沒有明示目標時不覆蓋既有 study

- 當伺服器上已有與來源相同 uuid 的 study，而未給 `overwrite_study_id`
- 則 `import_jatos_study` 必須拒絕，並寫出既有 study 的 id

### 要求：部署可在通過各道閘之後解析省略的 token

`import_jatos_study` 可像唯讀工具一樣，從 `JATOS_CREDENTIALS_FILE`／`JATOS_TOKEN` 解析省略的 token，使 token
不必進入對話（csc 裁定，2026-12-15；OpenSesame client 不這麼做）。解析必須在能力閘與已轉換來源閘之後進行，
絕不得代替 `JATOS_ALLOW_DEPLOY`，且解析不到 token 時必須在任何網路請求前拒絕。

#### 情境：解析到的 token 不會打開閘門

- 當 `JATOS_ALLOW_DEPLOY` 未設定，而環境中有可用的 token
- 則 `import_jatos_study` 必須拒絕，且不發任何網路請求

### 要求：部署只接受已轉換的 study 來源

`import_jatos_study` 必須接受 study 來源目錄，並在任何網路請求前拒絕：檔案輸入（`.jzip` 或其他封存檔），
或 `check_jatos_study` 回報錯誤的目錄。拒絕訊息必須說明如何轉換匯出：以 `build_jatos_study(adopt_from=...)`
收編進長期存在的來源；study 已在線上時，以該 study 的 JATOS 匯出為底。

#### 情境：封存檔被拒絕並附轉換說明

- 當 `import_jatos_study` 拿到一個 `.jzip` 的路徑
- 則它必須拒絕，且不發任何網路請求
- 且拒絕訊息必須指名 `build_jatos_study` 與 `adopt_from`

#### 情境：有檢查錯誤的來源被拒絕

- 當來源的 `.jas` 缺少 component uuid
- 則 `import_jatos_study` 必須拒絕，不發任何網路請求，並列出錯誤

### 要求：標題已被使用時，新的 uuid 需要確認

來源的 uuid 不在伺服器上、但有同標題的 study 時，`import_jatos_study` 必須拒絕，除非 `confirm_new_study` 為 true。

#### 情境：沿用既有標題的新 uuid 被拒絕

- 當伺服器上沒有 study 持有來源的 uuid，但有一個 study 標題相同
- 則 `import_jatos_study` 必須拒絕，不發任何寫入請求，並指名該 study
- 且 `confirm_new_study` 為 true 時必須建立新的 study

### 要求：就地更新依 uuid 配對 component，並保護執行中的 component

study 已存在時，`import_jatos_study` 必須依 uuid 配對來源與線上的 component，並回報哪些是配對（matched）、
新增（added）與停用（deactivated）。伺服器上維護的設定必須為 study 與**每一個**配對的 component 保留。
會停用線上 active component 的更新必須被拒絕，除非 `confirm_content_change` 為 true；拒絕訊息必須指名該 component。

#### 情境：多 component study 就地更新

- 當把兩個 component 的來源匯入到相同的兩個 component 之上
- 則兩個 component 的 id 都必須不變，且都必須保持 active

#### 情境：停用 active component 需要確認

- 當伺服器上有一個 active component，其 uuid 不在來源中
- 則更新必須被拒絕，不發任何寫入請求，並指名該 component
- 且 `confirm_content_change` 為 true 時，該 component 必須轉為 inactive，而不是被刪除

### 要求：內容量級確認使用任何腳本類型都有的量

內容量級確認必須使用任何腳本類型都有的量：標題、active component 數，以及 assets 總大小。線上 build 識別碼
與本地相同時必須略過。單純新增 component 不得因此需要確認。

#### 情境：內容相同不需確認

- 當線上 study input 帶著本地的 build 識別碼
- 則 `content_check` 必須是 `identical`，且不得要求內容確認

### 要求：更新從不悄悄取代不同的 study input

寫入前，`import_jatos_study` 必須比較伺服器與來源的 study input（忽略保留的 build 識別碼）。兩者不同時必須拒絕，
除非 `confirm_study_input_change` 為 true；拒絕訊息必須列出不同的鍵，並指出保留伺服器值的作法是
`check_jatos_study_input(write_back=True)`。study input 不得列在從伺服器沿用的設定之中。

#### 情境：線上修改擋下更新

- 當伺服器的 study input 有一個來源沒有的鍵
- 則更新必須被拒絕，不發任何寫入請求，伺服器的值必須不變

#### 情境：確認後以來源為準

- 當帶著 `confirm_study_input_change` 為 true 重做同一次更新
- 則線上 study input 必須等於來源的值加上 build 識別碼

### 要求：取回結果不假設其格式

`export_jatos_result_files` 必須以 JATOS 結果封存檔的配置，原樣寫出每筆 component result 的資料與每個上傳的
結果檔，並寫出一份索引，每筆 component result 一列，指名 study result、worker、狀態、batch 與 **component**
（id、uuid、title）。

#### 情境：不是 JSON 的資料原樣保留

- 當某筆 component result 的資料是 CSV 文字
- 則寫出的 `data.txt` 必須與它位元組相同

#### 情境：上傳檔案會被取回

- 當某筆 component result 有一個上傳檔案
- 則該檔案必須寫在該結果的 `files/` 目錄之下，並列在索引中

#### 情境：每筆結果都指名其 component

- 當封存檔含有兩個 component 的結果
- 則索引的每一列都必須帶有該結果的 component id 與 uuid

### 要求：結果檔匯出在寫入前先檢查

`export_jatos_result_files` 必須像 `export_jatos_results` 一樣核對 batch 歸屬，必須拒絕含有會寫到輸出目錄之外的
項目的封存檔，並必須回報 metadata 中列出、但封存檔裡沒有內容的 component result。

#### 情境：沒有內容的結果會被回報

- 當 metadata 列出一筆 component result，而封存檔中沒有它的資料與檔案
- 則回應必須把它列在 `component_results_without_content` 之下

### 要求：讀取結果不索取 study code

除非呼叫者要求，讀取結果不得索取 study code。batch 沒有 study link 時，`GET .../studyCodes` 會在伺服器上建立一個，
所以 `list_jatos_results`、`export_jatos_results` 與 `export_jatos_result_files` 回傳 `run_url: null`，並帶一個指名
`get_jatos_study_url` 的 `run_url_error`。`list_jatos_results` 與 `export_jatos_results` 接受 `with_run_url=true`
（CLI 為 `--with-run-url`），此時連結是篩選結果所用 batch 的連結。

#### 情境：讀取結果不留下 study link

- 當不帶 `with_run_url` 呼叫 `list_jatos_results` 或 `export_jatos_results`
- 則不得有任何請求送往 `studyCodes` 端點

### 要求：命令列無法部署

命令列入口必須透過與 MCP 工具相同的函式提供打包、檢查、唯讀伺服器查詢與取回結果，且不得提供任何在 JATOS
伺服器上匯入、更新或刪除 study 或 component 的指令。

#### 情境：import 不是指令

- 當以 `import` 呼叫命令列
- 則它必須以用法錯誤結束，且不發任何請求

### 要求：batch、batch session 與 group session 的狀態為唯讀

工具集不得提供任何建立、修改或刪除 batch、batch session 或 group session 的工具。這是政策，不是 API 的限制：
JATOS REST v1.1.0 支援這些寫入。

`groupStudy: true` 的 study 仍必須像其他 study 一樣被打包、檢查、部署並取回結果。

#### 情境：group study 不靠 session 工具即可部署

- 當匯入一個 `groupStudy: true` 的來源目錄
- 則匯入必須在與其他 study 相同的閘門下成功
- 且工具清單中不得有任何寫入 batch 或 session 的工具

### 要求：匯入前與伺服器比對身分

`check_jatos_study_identity` 必須把 study 來源的 study uuid、component uuid、batch uuid、標題與 assets 目錄名稱，
與 token 使用者看得到的 study 比對，只用 GET 請求，且不索取 study code。它必須回報四種組合之一（`update`、
`update_title_differs`、`new`、`new_same_title`），以及每個屬於其他 study 的 component 或 batch uuid。

#### 情境：讀取身分不留下任何東西

- 當呼叫 `check_jatos_study_identity`
- 則只得發 GET 請求，且不得有任何請求送往 `studyCodes` 端點

### 要求：身分報告描述線上的 study

study 在線上時，`check_jatos_study_identity` 還必須回報其鎖定狀態、每個線上 component 及其結果筆數，
以及上次部署是否看似出自本工具集。

#### 情境：線上 component 帶有結果筆數

- 當對一個在伺服器上的 study 呼叫 `check_jatos_study_identity`
- 則回應必須含有 `online_study.locked` 與 `online_components`，每個都帶結果筆數

### 要求：匯入拒絕屬於其他 study 的 uuid

`import_jatos_study` 必須在 pre-flight 中執行同樣的比對，並在任何寫入請求前拒絕：屬於其他 study 的
component uuid；以及 study 尚未在伺服器上時，屬於其他 study 的 batch uuid。

#### 情境：其他 study 的 component 在上傳前擋下匯入

- 當來源的 study uuid 不在伺服器上，但它有一個 component uuid 屬於其他 study
- 則 `import_jatos_study` 必須拒絕，不發任何寫入請求，並指名該 study 的 id 與標題

### 要求：新的身分只在要求時產生，並寫入來源

`build_jatos_study` 帶 `new_identity` 時，必須替換來源 study 檔中的 study uuid、每個 component uuid 與每個 batch
uuid，把先前的檔案保留在 `<source>.identity-backup/`，回傳新舊值，然後打包。它必須拒絕有檢查錯誤的來源，
不得與 `seed_from` 併用，與 `adopt_from` 併用時只適用於第一次收編。不帶 `new_identity` 的打包絕不得改變任何 uuid。

#### 情境：換新的身分是穩定的

- 當一個來源以 `new_identity` 打包後，再不帶它打包一次
- 則兩份封裝必須帶相同的 study uuid 與相同的 sha256

### 要求：在帶路徑前綴的伺服器上拒絕函式庫的絕對路徑

目標伺服器網址帶路徑前綴，且某個 asset 以 `/assets/javascripts/jatos.js` 載入 JATOS 函式庫時，
`import_jatos_study` 必須在任何網路請求前拒絕，並指名這些檔案。沒有前綴時不得拒絕該路徑。

#### 情境：前綴與絕對路徑

- 當網址是 `https://example.org/lab`，而 `index.html` 載入 `/assets/javascripts/jatos.js`
- 則匯入必須被拒絕，且沒有送出任何請求

### 要求：收編時正規化 JATOS 或打包會拒收的內容

收編必須把以 `/` 開頭的封存項目名稱視為相對路徑並說明，同時仍拒絕會寫到封存檔之外的項目。它必須把以 JSON
物件或陣列儲存的 study 或 component input 改寫成等價的 JSON 文字並回報。匯入回應必須帶有伺服器實際使用的
assets 目錄名稱。

#### 情境：開頭的斜線

- 當匯出封存檔含有 `/study.jas` 與 `/minimal/index.html`
- 則收編必須成功，且由該來源打包的封裝不得含有任何以 `/` 開頭的項目

### 要求：只有沒有結果的 study 或 component 可以刪除

`delete_jatos_study` 與 `delete_jatos_component` 必須只在伺服器回報目標的結果為零時才刪除，該筆數在 DELETE
之前的一刻讀取：study 是任何狀態、任何 batch 的 study result 皆為零；component 是 component result 為零。
筆數讀不到或讀不懂時必須拒絕。

`import_jatos_study` 不得發出 DELETE。

#### 情境：一筆結果就足以拒絕

- 當某個 study 有一筆狀態為 `PRE` 的 study result
- 則 `delete_jatos_study` 必須拒絕，且不送出 DELETE

#### 情境：讀不到筆數就拒絕

- 當結果 metadata 的請求失敗，或回應中沒有結果清單
- 則刪除工具必須拒絕，且不送出 DELETE

### 要求：刪除有自己的閘、精確的目標與稽核紀錄

study 鎖定時、由人開啟的能力閘 `JATOS_ALLOW_DELETE` 關閉時，以及給定的 id 與 uuid 在伺服器上不是同一個物件時，
刪除工具必須拒絕。active 的 component 另需 `confirm_active`。每次刪除與拒絕都必須寫入稽核紀錄。
`JATOS_ALLOW_DELETE` 必須與 `JATOS_ALLOW_DEPLOY` 分開：兩者互不開啟，agent 兩者都不開。

#### 情境：部署閘不會開啟刪除

- 當 `JATOS_ALLOW_DEPLOY` 為 `1`，而 `JATOS_ALLOW_DELETE` 未設定
- 則刪除工具必須拒絕，且不發任何請求
