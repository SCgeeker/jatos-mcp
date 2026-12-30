# jatos-study（delta — add-jatos-properties-read）

> [`openspec/changes/archive/2026-12-30-add-jatos-properties-read/specs/jatos-study/spec.md`](../../openspec/changes/archive/2026-12-30-add-jatos-properties-read/specs/jatos-study/spec.md)
> 的中文譯本。以原文為準，兩者不一致時依原文。原文的「SHALL」譯為「必須」、「SHALL NOT」譯為「不得」；
> 情境的 WHEN／THEN 譯為「當／則」。
> 本譯本只含該 change 的內容；之後的修改請看現行規範 [`openspec/specs/`](../../openspec/specs/)（英文）。

## 新增的要求（ADDED Requirements）

### 要求：可讀取 study 的完整屬性

`get_jatos_study_properties` 必須回傳 study 的屬性、每個 component 的屬性與每個 batch 的屬性，並以單一個帶
`withComponentProperties=true` 與 `withBatchProperties=true` 的 `GET /jatos/api/v1/studies/{id}/properties` 讀取。
它也必須回傳 JATOS 欄位 `ok`、`study_id`、`study_uuid`、`run_url` 與 `jatos_gui_url`。

#### 情境：看得到 batch 上限與保留的設定

- 當 study 設了 `endRedirectUrl`，且有一個 `maxTotalWorkers` 為 50 的 batch
- 則回應必須帶有該 `endRedirectUrl` 與該 batch 的 `maxTotalWorkers`

#### 情境：component 帶著它的設定

- 當 study 有兩個 component
- 則回應必須列出兩者，並帶有各自的 `htmlFilePath`、`active`、`reloadable` 與 component input

### 要求：讀取屬性不改變伺服器上的任何東西

`get_jatos_study_properties` 必須只發 GET 請求，不得請求 study code，且必須回傳 `run_url: null`，並附上指名
`get_jatos_study_url` 的 `run_url_error`。任何工具都不得對 `/studies/{id}/properties` 或 `/batches/{id}` 發 PATCH。

#### 情境：不寫入、不取 study code

- 當呼叫 `get_jatos_study_properties`
- 則除了 GET 之外不得發出任何請求，也不得對 `studyCodes` 端點發出請求

### 要求：study 成員以人數回報

屬性回應必須回報 study 成員的人數，且不得包含他們的使用者名稱（使用者名稱常是電子郵件地址）。

#### 情境：成員名稱不外流

- 當伺服器回傳兩位帶使用者名稱的成員
- 則回應必須帶 `member_count` 2，且不含任何一個使用者名稱

### 要求：input 同時以原樣與解析後的值回傳

study、component 與 batch 的 input 必須以存放的原樣回傳，能解析為 JSON 時也必須一併回傳解析後的值；無法解析的值
必須照樣回報，不得讓呼叫失敗。伺服器若把 study input 放在 `jsonData` 底下，必須以同樣方式讀取。

#### 情境：舊別名中的 study input

- 當伺服器回傳 `jsonData` `"{\"n\":3}"` 而沒有 `studyInput`
- 則回應中解析後的 study input 必須是 `{"n":3}`

### 要求：batch 探索帶著 batch 屬性

`list_jatos_batches` 必須為每個 batch 另外回報其 uuid、`maxActiveMembers`、`maxTotalMembers`、`maxTotalWorkers`、
comments 與 batch input，既有欄位維持不變。

#### 情境：既有欄位保留

- 當呼叫 `list_jatos_batches`
- 則每個 batch 必須仍帶有 `batch_id`、`title`、`active`、`is_default` 與 `active_worker_types`
