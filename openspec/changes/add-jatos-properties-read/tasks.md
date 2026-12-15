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
- [x] 4.1 本機 JATOS 3.11.3（9000）：多 component、多 batch、group study 的回應形狀與 schema 一致
  - 2026-12-15：同兩件官方範例以新 study 匯入後讀取，apiVersion 1.1.0，頂層欄位與 cortex 相同，
    只發 GET，無成員名稱。lab.js Flanker（builder 匯出經 jatos-mcp 打包、新身分）在兩台亦通過。
  - 補測：官方 group_and_batch_test（groupStudy、2 component）換新身分，來源另加第二個 batch，
    兩台各以新 study 匯入。component 順序、兩個 batch 的上限／worker type／comments／`batch_input`、
    `groupSessionWriteScope`（MEMBER）、`study_input`、member_count 皆正確，只發 GET。
    JATOS 會重排 input 的空白：比對請用 `value`，不要用 `raw`。未涵蓋：`componentInput` 有內容（僅單元測試）。
- [x] 4.2 cortex：`apiVersion`、`withBatchProperties` 生效、欄位名稱、`members` 實際內容、只發 GET（csc 指定的 study）
  - 2026-12-15：官方範例 OSWeb lexical-decision 與 jsPsych 7 simple RT 各以新 study 匯入後讀取。
    apiVersion 1.1.0；每次讀屬性只發 2 個 GET；鍵名為 `components`／`batches`／`studyInput`／
    `componentInput`／`batchInput`；`members` 為 `{id, username}`，輸出只有人數；batch 與
    `list_jatos_batches` 一致。回應另有 `groupSessionWriteScope`（已補進輸出）與 `descriptionHash`（內部值，不輸出）。
  - 發現：官方範例的 uuid 可能已屬於伺服器上他人的 study；身分比對看不到它，JATOS 回 403。
    `import_jatos_study` 的 403 結果現在帶 `hint`，指向 `build_jatos_study(new_identity=True)`。
- [x] 4.3 另一台公開 JATOS 伺服器上收案中的真實 study（2 個，唯讀；不匯入、不取碼、不讀結果）
  - 2026-12-15：各 1 個 component（`componentInput` 有內容，解析成功）、7 與 8 個 batch（順序、欄位、
    `batch_input` 解析與 `list_jatos_batches` 一致），只發 GET，成員只回人數。補上了 4.1 未涵蓋的
    `componentInput` 有內容與多 batch 的真實情況。
