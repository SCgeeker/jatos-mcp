# Evidence — build_jatos_study／check_jatos_study 對官方範例（tasks 4.3、4.4、5.2、5.3）

日期：2026-12-14。輸入：jatos.org「Example Studies」列出、`JATOS/JATOS_examples`（`main`，Apache-2.0）
下載得到的 27 個 `.jzip`（頁面上的 `.zip`／`.osexp.zip` 不是 JATOS 封存檔，不在其列），
以及 fork 內的 `test/resources/potato_compass.jzip`。

## 結果摘要

- **27／27 零錯誤**（含 79 個 component 的 jsPsych 8、4 個 group study）。
- **27／27 打包決定性**：同一來源兩次打包 SHA-256 相同。
- **27／27 round-trip**：解開 → 打包 → 解開，assets 逐位元組相同（含 `.DS_Store`、`*~` 等雜檔），
  `.jas` 只差 `jatos_mcp_build_id`；再打包一次 `build_id` 與 SHA-256 不變。
- 每個範例都有 `BUILD_ID_NOT_READ` 警告——預期中，沒有任何官方範例讀 `jatos_mcp_build_id`。

## 各範例的警告（5.3）

| 範例 | component | 錯誤 | 警告（BUILD_ID_NOT_READ 以外） |
|---|---|---|---|
| 2048 | 1 | 0 | — |
| audio_recording | 1 | 0 | — |
| clock_drawing | 1 | 0 | — |
| consent_form | 1 | 0 | — |
| deary_liewald_with_psytoolkit | 1 | 0 | — |
| drawing_and_upload | 2 | 0 | — |
| group_and_batch_test | 2 | 0 | — |
| group_chat | 2 | 0 | — |
| hello_world | 5 | 0 | — |
| invaders_with_phaser | 1 | 0 | — |
| jspsych_7_simple_reaction_time_task | 1 | 0 | — |
| jspsych_8_examples | 79 | 0 | — |
| ouvrai_vr_demo | 1 | 0 | —（修正前：NO_SUBMIT_CALL×1, NO_END_CALL×1） |
| p5.js_examples | 5 | 0 | ABSOLUTE_PATH×5 |
| potato_compass | 3 | 0 | — |
| prisoners_dilemma | 3 | 0 | — |
| prolific_example | 2 | 0 | — |
| randomize_task_order_between_workers | 4 | 0 | — |
| randomize_tasks_between_workers | 4 | 0 | — |
| results_as_csv_example | 1 | 0 | — |
| saccade_eye_tracking | 1 | 0 | — |
| self_regulation_survey | 1 | 0 | — |
| snake_game | 3 | 0 | ABSOLUTE_PATH×1 |
| stroop_(psychopy) | 1 | 0 | —（修正前：NO_JATOS_JS×1） |
| study__group__and_batch_session | 2 | 0 | — |
| survey.js_ui_example | 4 | 0 | — |
| video_example_study | 4 | 0 | PLAIN_HTTP×5 |

## 「接線檢查只能是警告」的實證

這 27 個範例在 JATOS 上都是能跑的，但第一版掃描對其中 2 個找不到接線：

| 範例 | 警告 | 實際接線方式 | 掃描為何看不到 |
|---|---|---|---|
| Stroop (PsychoPy) | `NO_JATOS_JS` | `stroop.js` 執行期 `jQuery.getScript("jatos.js")` | 不是 `<script src>`，是動態載入 |
| VR Target Touch (Ouvrai) | `NO_SUBMIT_CALL`、`NO_END_CALL` | `demo.js` 把 `jatos` 存成別名 `jatosApi` 後呼叫 | 掃描比對的是字面 `jatos.<函式>` |

若把它們當錯誤，就會擋下兩份官方、可運作的 study。這兩種寫法隨後納入掃描規則（design D3「誤報修正」），
目前 27 個範例已無接線類警告；但掃描終究是字面比對，更間接的包裝（例如解構 `const {endStudy} = jatos`、
框架打包後的壓縮名稱）仍可能看不到，所以接線維持警告級。

其餘警告是真實的可攜性問題，不是誤報：

- p5.js：5 個頁面以 `/study_assets/p5js-example/...` 載入函式庫，study 的 `dirName` 一改（例如匯入時
  同名目錄已存在，JATOS 會改名）就 404。
- Snake：`/assets/favicon.ico` 依賴 JATOS 本身的路徑。
- Video：以 `http://` 載入影片，在 https 的 JATOS 上會被瀏覽器當混合內容擋下。

## OSWeb（本機驗證，不入庫）

`opensesame-osweb-mcp` 的 4 份 OSWeb 匯出（`visual_search_demo`、`WCST`、`NfC`、`NeedforCognition01`）：

- 原檔 4／4 報 `COMPONENT_UUID_MISSING`——它們由修正前的打包程式產生，component 沒有 uuid，
  正是 `fix-jatos-inplace-update`（BUG-017）修掉的那個缺陷。檢查抓到了它。
- 補上 component uuid 後 4／4 零錯誤、決定性、round-trip 皆過；`jatos.*` 呼叫在 OSWeb 自帶的
  `js/jatos.js` 中找到，沒有接線警告。

這些檔案含 GPL 的 OSWeb 程式與使用者的實驗腳本，因此不放進本（公開、Apache-2.0）fork 的測試 fixture。
