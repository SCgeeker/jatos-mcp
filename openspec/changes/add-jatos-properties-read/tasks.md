# Tasks — add-jatos-properties-read

## 1. Spec
- [x] 1.1 `jatos-study` ADDED：完整屬性唯讀、不取碼、成員只回人數、輸入欄位解析
- [x] 1.2 `openspec validate add-jatos-properties-read --strict` 通過

## 2. 實作
- [x] 2.1 `properties.py`：把 JATOS 回應正規化（study／component／batch 欄位、輸入解析、`jsonData` 別名、成員人數）
- [x] 2.2 `get_jatos_study_properties`（唯讀，只發一個 GET；JATOS 必含欄位；`run_url: null`）
- [x] 2.3 `list_jatos_batches` 補欄位（既有欄位不變）
- [x] 2.4 `jatos-cli properties`
- [x] 2.5 單元測試（假伺服器）；CI 工具數 16

## 3. 文件
- [x] 3.1 README 與手冊中英兩版

## 4. 實測（csc 的電腦）
- [ ] 4.1 本機 JATOS 3.11.3（9000）：多 component、多 batch、group study 的回應形狀與 schema 一致
- [ ] 4.2 cortex：`apiVersion`、`withBatchProperties` 生效、欄位名稱、`members` 實際內容、只發 GET（csc 指定的 study）
