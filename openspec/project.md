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

## 沿用的慣例（來源：`opensesame-osweb-mcp/openspec/specs/mcp-interface`）

- Tool 命名 `<verb>_<noun>`，動詞限 `open`、`list`、`get`、`set`、`save`、`build`、`run`、`check`、`import`、`export`、`delete`。
  `delete` 於 2026-12-15 依擁有者裁定加入，只用於「沒有結果的 study 或 component」（design D13）。
- 成功回應是一個扁平 JSON 物件（`ok: true` 加上結果欄位，一句話可說完的結果放 `summary`）；錯誤回應 `{isError:true, content:[…]}`，handler 不 throw。
- JATOS 工具回應必含 `ok`、`study_id`、`study_uuid`、`run_url`、`jatos_gui_url`。
- 端點的缺席不得當作閘門；以單複數外推端點是錯的，一律查 `jatos-api.yaml` ＋ `gui.routes`。
- 每個 change 必須帶規範 delta（`specs/<capability>/spec.md`）。
