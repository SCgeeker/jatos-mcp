# keep-result-identity-and-refuse-stale-files — 識別欄不得被腳本頂替，匯出不得混入上次的檔案

## Why

2026-12-30 以離線封存在 main `3e4e617` 上重現兩個無聲的錯誤：

1. **腳本變數蓋掉 JATOS 的識別欄。** `export_jatos_results` 先填入 `jatos_result_id`、`worker_id`、`studyState`，再用
   context 與該列的變數更新。腳本若記了同名變數，主 CSV 的值就是腳本的，回應仍是 `ok: true`，受試者可能對錯人。
   這違反既有規範「Every exported row names its result, worker and state」（值須取自 `metadata.json`）。
2. **上次匯出的檔案留在新索引旁邊。** `export_jatos_result_files` 先匯出全部、再以 `state="FINISHED"` 匯出到同一個資料夾時，
   未完成者的資料夾仍在，索引卻沒有它。逐資料夾讀資料的人會讀到不該有的受試者。

## What Changes

- 識別欄永遠是 JATOS 的值。同名的腳本變數（含 context）改放 `script_<名稱>`，並在 `renamed_columns` 回報；
  該名稱已被別的變數使用時再加一次前綴。不丟棄腳本的值，也不因此讓匯出失敗。
- `out_dir` 已有這次不會寫到的結果檔時拒絕，什麼都不寫。不自動刪除，因為只有使用者知道舊檔還要不要。
  結果增加後重新匯出到同一個資料夾仍可以。

## Impact

- `server.py`、`results_archive.py`、README 與手冊（中英文）。
- 沒有同名變數時，主 CSV 的欄位、順序與內容不變；回應多一個 `renamed_columns: {}`。
- 有同名變數時，讀 `worker_id` 等欄卻期待腳本值的分析程式要改讀 `script_worker_id`。
