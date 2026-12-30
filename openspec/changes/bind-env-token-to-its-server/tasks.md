# Tasks

- [x] 1. 先寫測試並確認失敗：未設 `JATOS_URL`、網址不符（有／無憑證檔）、部署路徑
- [x] 2. `_credentials.py`：`JATOS_TOKEN` 綁定 `JATOS_URL`
- [x] 3. 更新 `server.py`、`cli.py`、README 的說明文字
- [x] 4. 變異測試：不比對、一律拒絕、略過「未設 `JATOS_URL`」
- [x] 5. 全套測試與 `openspec validate --strict`
