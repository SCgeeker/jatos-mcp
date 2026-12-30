# account-every-result-in-exports — 匯出要交代每一位受試者，篩選不得混入別的 study

## Why

2026-12-30 在本機 JATOS 3.11 實測到兩個無聲的錯誤：

1. **沒留下資料的受試者整筆消失。** `export_jatos_results` 從封存裡的 `data.txt` 列舉結果，所以沒有資料檔的
   結果不存在於回應裡。官方範例 Snake Game：伺服器 4 筆，匯出回報 1 筆，`results_without_rows: []`、`ok: true`。
   同一缺陷在 `opensesame-osweb-mcp` 為 BUG-026（`d0eb35e`），移植時沒有帶過來。
2. **`component_id` 篩選無效，還會混入別的 study。** 工具同時送 `studyUuid` 與 `componentId`，而 JATOS 對 selector
   取聯集。對甲 study 指定乙 study 的 component，CSV 混進乙的受試者，仍回 `ok: true`。
   這違反既有規範「Result selectors are sent singly and checked by the tool」。

兩者都讓招募與流失的分母算錯，且使用者無從察覺。

## What Changes

- 結果的權威集合改取自封存的 `metadata.json`；`data.txt` 只決定「這一筆有沒有列」。
- metadata 分三態：可讀（含 0 筆）、可讀但與資料檔不一致、缺檔或損毀。第三態下無法套用的篩選一律拒絕。
- `component_id` 先驗證屬於該 study，不送給 JATOS，下載後依 metadata 篩選。
- 每次匯出另寫 `<檔名>.results.csv`，每筆結果一列並標明資料狀態（使用者 2026-12-30 裁定）。主 CSV 不加空白列，
  那會被當成一個 trial。
- `export_jatos_result_files`：索引納入沒有內容的 component result；同樣回報 metadata 狀態。
- 輸出資料夾不存在時自動建立。

## 與 opensesame-osweb-mcp `d0eb35e` 的刻意差異

- 該版以 `bool(meta_map)` 判定，會把「可讀但 0 筆」說成 unavailable；這裡以能否解析且結構符合判定。
- 該版在 metadata 不可用又帶 `state` 時丟掉所有列而回 `ok: true`；這裡拒絕。

## Impact

- `server.py`（`_records_from_results_zip`、`export_jatos_results`、`export_jatos_result_files`）、`results_archive.py`、README。
- `result_count` 變大是修正，不是新資料；`export_jatos_result_files` 的 `study_result_count`、`component_result_count`
  與索引列數現在含沒有內容的結果。
