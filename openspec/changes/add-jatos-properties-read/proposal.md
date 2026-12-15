# add-jatos-properties-read — 唯讀工具：study、component 與 batch 的完整屬性

## Why

現有工具都在讀 `GET /studies/{id}/properties`，但各自只挑出需要的幾個欄位，沒有一個工具把完整屬性交給使用者。
匯入時刻意保留的六項線上設定（`endRedirectUrl`、`studyEntryMsg`、comments、linearStudy、allowPreview、groupStudy）、
batch 的人數上限與 batchInput、component 的 reloadable 與 componentInput，目前都看不到。
編輯這些屬性仍由人在 JATOS 網頁上進行（已記為工具限制），所以至少要讓人與 agent 看得到它們的值。

## 裁定（csc，2026-12-15，依開發計畫文件的四項建議）

1. study 成員只回人數，不回使用者名稱（JATOS 的使用者名稱常是電子郵件）。
2. 第一版不比對本機來源；以 `source_dir` 比對全部屬性留待第二版。
3. 不另做 MCP resource。
4. 真機測試可用 cortex，只做唯讀呼叫，限定在 csc 指定的 study；在 csc 的電腦上執行（雲端環境連不到 cortex）。

## What Changes

- 新工具 `get_jatos_study_properties(url, token, study_uuid_or_id)`：一次
  `GET /studies/{id}/properties?withComponentProperties=true&withBatchProperties=true`，回傳 study、每個 component、
  每個 batch 的完整屬性與 JATOS 必含欄位；`run_url` 恆為 `null`（不取 study code）。
- `list_jatos_batches` 每個 batch 多回人數上限、comments、batchInput、uuid；既有欄位不變。
- 命令列新增 `jatos-cli properties <study>`。
- 工具數 15 → 16。

## 不在本 change 內

- 任何寫入（`PATCH /studies/{id}/properties`、`PATCH /batches/{id}`、建立或刪除 batch）：design D7 與已知限制不變。
- batch session、group session 的讀取。
- 與本機來源的比對（第二版）。

## Impact

- 規格：`jatos-study` 新增要求（見 `specs/jatos-study/spec.md`）。
- 程式：`server.py`（共用讀取函式、新工具、`list_jatos_batches` 欄位）、新模組 `properties.py`（純函式）、`cli.py`。
- 文件：README 與手冊中英兩版、CI 的工具數檢查。
