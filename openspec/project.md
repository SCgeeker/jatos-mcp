# Project context — jatos-mcp

## 目的

JATOS 對 study 的唯一技術要求是：每個 component 是一份 HTML，並載入 `jatos.js`。
因此互動式問卷、行為實驗、遊戲都能在同一台 JATOS 上收資料（調查見專案文件
「JATOS 支援的資料收集腳本調查與 AI client 工具集計畫草案」，2026-12-14）。

本工具集是**與腳本類型無關的那一層**：打包、檢查、部署、取回資料。

## 分工（使用者裁定，2026-12-14）

```
 各類腳本工具集（生成＋測試）              本工具集（與類型無關）
┌────────────────────────────┐
│ opensesame-osweb-mcp       │──┐
├────────────────────────────┤  │  study 來源目錄      ┌──────────────────────┐      ┌───────┐
│ （未來）jsPsych 工具集      │──┼───────────────────▶│ jatos-mcp            │─────▶│ JATOS │
├────────────────────────────┤  │  ＝ 一份 .jas        │ 打包／檢查／部署／取回 │◀─────│       │
│ （未來）問卷、遊戲工具集    │──┘    ＋ 一個 assets 目錄 └──────────────────────┘      └───────┘
└────────────────────────────┘
```

- 交接介面是 **study 來源目錄**（定義見 `specs/jatos-study`），不是 Python API。
- `opensesame-osweb-mcp` 現有的 JATOS 工具是本工具集的**起點**：先複製過來泛化，
  兩邊並存；`opensesame-osweb-mcp` 何時改為呼叫本工具集，另開 change 決定。

## 版本目標

| 元件 | 版本 | 依據 |
|---|---|---|
| JATOS | 3.11.x（查證依據：3.11.3） | JATOS `v3.11.3` 的 `VERSION` |
| JATOS REST API | v1.1.0 | `jatos-api.yaml` |
| JAS（study 屬性檔）schema | `"version": "3"` | jatos.org「JATOS Study Archive (JZIP)」 |
| Python | 3.10 以上（uv 管理；CI 在 3.10 與 3.13、Windows 與 Linux 上測試） | `mcp` 1.x 的下限 |

`apiVersion` 不是 build 識別碼：同為 1.1.0 的伺服器路由集仍可能不同，採用新伺服器要實測。

## JATOS REST 1.1.0 端點事實

2026-12-30 對照本 fork 的 `modules/gui/conf/gui.routes` 與 `modules/gui/app/`（JATOS 3.11.3）確認。

- **匯入**：`POST /study`（單數）已標 deprecated，建議改用 `POST /studies`；單數仍可用，現行程式用它。
  回應是 `{"apiVersion", "data": {"id", "uuid", …}}`，新建 201、更新 200；較舊的版本把 `id`、`uuid` 放在頂層。
- **刪除**：只有 `DELETE /studies/{id}`（複數）。
- **取碼**：`GET /studies/{id}/studyCodes` 已標 deprecated，建議改用同路徑的 POST；GET 仍可用。
  省略 `batchId` 時用該 study 的預設 batch。**取碼會寫入**：General 與 MTurk 沒有連結時建立一筆；
  Personal 每次呼叫都建立新的 worker 與連結。它不檢查該 batch 是否啟用這種 worker type，要自己讀 `allowedWorkerTypes`。
- **worker type 常數**：`PersonalSingle`、`PersonalMultiple`、`GeneralSingle`、`GeneralMultiple`、`MT`（介面上顯示為 MTurk）。
- **batch 可經 REST 讀寫**：`/studies/{id}/batches`（GET、POST）、`/batches/{id}`（GET、PATCH、DELETE）、
  `/batches/{id}/session`（GET、PATCH）。本工具集依政策只讀，不是做不到。
- **屬性**：`/studies/properties` 與 `/studies/{id}/properties` 可加 `withBatchProperties=true`、`withComponentProperties=true`。
  batch 陣列的鍵名是 `batches`，不是 Java 欄位名 `batchList`；鍵名以實際回應或 `jatos-api.yaml` 為準。
- **只限 ADMIN**：`/admin/status`、`/admin/logs/*`、`HEAD /studies/{id}`。角色不足時回 `401 INVALID_API_TOKEN`，
  與 token 真的無效時相同，所以不能用來判斷 token；改用 `/admin/token` 加 `/studies/properties`。

## 沿用的慣例（來源：`opensesame-osweb-mcp/openspec/specs/mcp-interface`）

- Tool 命名 `<verb>_<noun>`，動詞限 `open`、`list`、`get`、`set`、`save`、`build`、`run`、`check`、`import`、`export`、`delete`。
  `delete` 於 2026-12-15 依擁有者裁定加入，只用於「沒有結果的 study 或 component」（design D13）。
- 成功回應是一個扁平 JSON 物件（`ok: true` 加上結果欄位，一句話可說完的結果放 `summary`）；錯誤回應 `{isError:true, content:[…]}`，handler 不 throw。
- JATOS 工具回應必含 `ok`、`study_id`、`study_uuid`、`run_url`、`jatos_gui_url`。
- 端點的缺席不得當作閘門；以單複數外推端點是錯的，一律查 `jatos-api.yaml` ＋ `gui.routes`。
- 每個 change 必須帶規範 delta（`specs/<capability>/spec.md`）。
