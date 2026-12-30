# warn-on-foreign-export-and-log-study-identity — 收編時提示可能拿錯實驗，部署記錄寫明是哪個 study

## Why

`opensesame-osweb-mcp` 準備移除舊部署工具 `jatos_import_study`，2026-12-30 逐條核對時發現兩個缺口：

1. **拿錯實驗沒有提示。** 更新哪個 study 由來源目錄決定。把 B 實驗的匯出檔收編進 A 的來源，會保留 A 的 uuid 與標題、
   換成 B 的內容，回應裡沒有任何提示（以兩份合成的 OSWeb 匯出重現）。之後部署時標題與 component 數都和線上相同，
   很可能直接覆蓋 A。舊工具以實驗檔裡的 uuid 決定對象，沒有這個問題。
2. **部署記錄認不出 study。** 記錄沒有 study uuid，全新部署連 study id 也沒有，只能靠目錄名稱與時間推測。

## What Changes

- 匯出檔的 study uuid 與來源不同時，`adopt.uuid_mismatch` 列出兩個 uuid，`adopt.notes` 說明如何判斷與還原。
- 匯入的每筆記錄在讀得到來源之後都帶 `study_uuid`；`deployed`、`updated-in-place` 另帶 `study_id`。
  已知是哪個線上 study 的拒絕事件也帶 `study_id`。

## 為什麼提示而不拒絕

lab.js 與 jsPsych Builder 每次匯出都換 uuid，uuid 不同是它們的常態；一律拒絕等於不能重新收編。
OSWeb 的 uuid 不會變，不同就很可能是拿錯。工具與腳本類型無關，不猜匯出檔出自哪個工具，由訊息說明兩種情況。

## Impact

- `adopt.py`、`server.py`。既有欄位不變，只新增。
