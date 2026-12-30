# read-one-study-only — 讀 study 屬性時只查那一個 study，並列出伺服器沒回的欄位

## Why

`get_jatos_study_properties` 在本 repo 與 fork `SCgeeker/JATOS-MCP-dev`（PR #5）各實作了一次。
本 repo 的版本欄位較完整，保留；fork 版有三點較好，併入：

1. **只查指定的 study。** 現行版本先抓整個帳號的 study 清單來找 id，等於每次都讀到其他 study。
   `GET /studies/{id}/properties` 本身就接受 id 或 uuid。
2. **分得出「沒有回傳」與「值是空的」。** 現行版本兩者都顯示 null。
3. **不合格的 study 參照在發出請求前就拒絕。** 參照會成為網址路徑的一段。

## What Changes

- 只發一個 GET；`study_uuid_or_id` 只接受英數字與連字號。
- 新增 `missing_fields`；回應沒有 batch 清單時回報錯誤，不當成「沒有 batch」。
- 既有欄位與格式不變。

## Impact

- 程式：`server.py`、`properties.py`。規範：`jatos-study` 修改 2 條、新增 1 條。
- 曾使用 fork 版的人：`batchInput`／`studyInput` 改為 `batch_input`／`study_input`（`raw`＋`value`），
  `worker_types` 改為 `allowedWorkerTypes`，batch 的 `id` 改為 `batch_id`。
