# specify-result-csv-and-rest-facts — 把結果 CSV 與 REST 行為寫進規範，並移植守護它們的測試

## Why

`opensesame-osweb-mcp` 準備移除 6 個查詢與下載工具，改用本工具集（2026-12-30，使用者同意先補本工具集再移除）。
功能都在，但有兩個缺口：

1. **規範沒寫。** 主 CSV 的格式、作答檔的兩種形態、壞行計數、context 展開、錯誤訊息與網址處理都有測試，
   條文卻只在來源專案。來源專案移除工具時會一併移除條文，之後就沒有任何規範記載。
2. **測試沒移植。** 其中 batch 篩選那 7 項最重要：batch 與 study 一起送出時 JATOS 取聯集，
   會把別的研究的資料混進匯出檔，而且看不出來。

## What Changes

- 規範：`mcp-interface` 新增 8 條。描述的是現有行為，沒有改變行為。
- 測試：移植 15 項，另補 3 項條文有寫但沒有測試守護的行為（主 CSV 的位元組、過長的錯誤內容、匯入回應的兩種形狀）。
- REST 1.1.0 的端點事實收進 `openspec/project.md`。
- `list_jatos_batches` 的說明寫著「沒有 batch 建立端點」，在 API 1.1.0 不正確，改為「依政策不做」。

## 與來源條文不同的地方

逐條對照本 fork 的 `gui.routes` 與 `Api.java`（JATOS 3.11.3，API 1.1.0）後，兩處沒有照抄：

- 來源寫匯入回應**不**包在 `data` 裡。3.11.3 的 `Api.importStudy` 會包；本工具兩種形狀都接受。
- 來源沒有提到 `GET /studies/{id}/studyCodes` 在此版已標為 deprecated，建議改用 POST。GET 仍可用，本 change 不改。

## Impact

- 程式：`server.py` 只改兩處說明文字。
