"""add-jatos-results-export §2 — 從 JATOS 下載 results zip → OpenSesame 格式 CSV，
＋ list_jatos_results 發現工具 ＋ download_jatos_data prompt。

對應規範：openspec/changes/add-jatos-results-export（design D1–D6）。
預設以合成封存（結構同 JATOS 3.11 匯出）執行；CI 免伺服器。

以真實資料本機驗證：環境變數 `JATOS_MCP_RESULTS_ZIP` 指向一或多個 JATOS results zip
（以 `os.pathsep` 分隔：Windows 為 `;`，其他為 `:`），本檔依賴封存的測試即改跑那些檔案，
期望值（列數、result id、worker、state）由封存本身的 metadata.json 與 data.txt 推得。
**真實受試者資料不得提交進本 repo（本 repo 可能公開）**，請放在 repo 之外。

doc-grounded 精修（JATOS_docs Results-Archive-ZIP schema）：
- zip 資料夾 study_result_<x>/comp[-_]result_<y>/data.txt（hyphen 或 underscore 皆須容忍）；
- studyState 有 6 種（PRE/STARTED/DATA_RETRIEVED/FINISHED/ABORTED/FAIL）；
- metadata.json 的 studyResults[].{id, studyState, workerId} 為 join 權威來源。
"""
import csv
import io
import json
import os
import re
import zipfile

import pytest

from jatos_mcp import server
from jatos_mcp.server import download_jatos_data_prompt

META_COLS = ["jatos_result_id", "worker_id", "studyState"]


def _synthetic_archive() -> bytes:
    """A synthetic results archive with the structure of a real JATOS 3.11 export.

    The source project tested against `jatos_results_drm.zip`, captured from a real server.
    That capture stays in the private source repository; this stand-in reproduces its shape
    with invented values: one FINISHED study result (id 206, worker 1), a hyphenated
    `comp-result` folder, `data.txt` holding one `{"data": [...], "context": {...}}` object
    with 81 rows, an empty-string key, and rows that do not all share the same columns.
    """
    rows = []
    for i in range(81):
        row = {"subject_nr": 1, "count_trial": i, "response": "z" if i % 2 else "m",
               "response_time": 400 + (i * 37) % 300, "correct": i % 3 != 0, "": "junk"}
        if i < 20:
            row["practice"] = "yes"          # only some rows carry this column
        if i % 9 == 0:
            row["typed_response"] = "word %d" % i
        rows.append(row)
    context = {"browser": {"name": "Synthetic", "version": "1.0"},
               "screen": {"width": 1920, "height": 1080}}
    meta = {"apiVersion": "1.1.0", "data": [{
        "studyId": 197, "studyUuid": "00000000-0000-4000-8000-000000000197",
        "studyTitle": "synthetic",
        "studyResults": [{
            "id": 206, "uuid": "00000000-0000-4000-8000-000000000206",
            "studyState": "FINISHED", "workerId": 1, "workerType": "Jatos",
            "batchId": 197, "batchTitle": "Default", "groupId": None,
            "componentResults": [{
                "id": 206, "componentId": 198, "componentState": "FINISHED",
                "path": "\\study_result_206\\comp-result_206", "files": []}],
        }],
    }]}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("study_result_206/comp-result_206/data.txt",
                    json.dumps({"data": rows, "context": context}))
        zf.writestr("metadata.json", json.dumps(meta))
    return buf.getvalue()


RESULTS_ZIP_ENV = "JATOS_MCP_RESULTS_ZIP"
ALL_STATES = ("PRE", "STARTED", "DATA_RETRIEVED", "FINISHED", "ABORTED", "FAIL")


def _archive_params():
    raw = os.environ.get(RESULTS_ZIP_ENV, "").strip()
    if not raw:
        return [pytest.param(None, id="synthetic"),
                pytest.param("empty-first", id="synthetic-empty-first")]
    paths = [p.strip() for p in raw.split(os.pathsep) if p.strip()]
    return [pytest.param(p, id="local-%d" % i) for i, p in enumerate(paths)]


def _expected(zip_bytes: bytes) -> dict:
    """Expected values read straight from the archive, without the parser under test.

    Per result id (from the `study_result_<id>` folder): worker and state from metadata.json,
    and a row count that is an upper bound: rows of a parsable JSON document, or else the
    non-empty lines of an unterminated array. The parser must account for every one of them,
    either as a record or as an unparsed line, so `records + bad_lines == rows`.
    """
    zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    meta = {}
    try:
        doc = json.loads(zf.read("metadata.json").decode("utf-8", "replace"))
        studies = doc.get("data", []) if isinstance(doc, dict) else doc
        for study in studies or []:
            for sr in study.get("studyResults", []):
                meta[int(sr["id"])] = (sr.get("workerId"), sr.get("studyState"))
    except KeyError:
        pass
    order, rows, state = [], {}, {}
    for name in sorted(n for n in zf.namelist() if n.endswith("data.txt")):
        m = re.search(r"study_result_(\d+)", name)
        if not m:
            continue
        rid = int(m.group(1))
        if rid not in order:
            order.append(rid)
        raw = zf.read(name).decode("utf-8", "replace")
        try:
            obj = json.loads(raw)
            n = len(obj["data"]) if isinstance(obj, dict) else len(obj)
        except (ValueError, KeyError, TypeError):
            n = sum(1 for line in raw.splitlines() if line.strip() not in ("", "[", "]"))
        rows[rid] = rows.get(rid, 0) + n
        state[rid] = meta.get(rid, (None, None))[1]
    # 結果的權威集合是 metadata.json；沒有資料檔的結果也算（account-every-result-in-exports）
    for rid, (_worker, st) in meta.items():
        rows.setdefault(rid, 0)
        state.setdefault(rid, st)
    return {"order": order, "ids": sorted(meta) or order, "rows": rows, "state": state, "meta": meta}


def _empty_first_archive() -> bytes:
    """Real archives can open with a result that has no rows (participant left before the first
    trial: data.txt is just "["), so the first record comes from a later result."""
    meta = {"data": [{"studyResults": [
        {"id": 31, "studyState": "STARTED", "workerId": 4},
        {"id": 32, "studyState": "FINISHED", "workerId": 5},
        {"id": 33, "studyState": "ABORTED", "workerId": 6}]}]}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("study_result_31/comp-result_1/data.txt", "[")
        zf.writestr("study_result_32/comp-result_2/data.txt",
                    json.dumps({"data": [{"a": i, "": "x"} for i in range(4)]}))
        zf.writestr("study_result_33/comp-result_3/data.txt", '[{"a":1},\n{"a":2},\n')
        zf.writestr("metadata.json", json.dumps(meta))
    return buf.getvalue()


def _first_rid_with_rows(exp: dict):
    """The result the first record comes from: the first one in archive order that has rows."""
    return next(rid for rid in exp["order"] if exp["rows"][rid] > 0)


def _rows_in_state(exp: dict, wanted: str) -> int:
    return sum(n for rid, n in exp["rows"].items() if not wanted or exp["state"][rid] == wanted)


@pytest.fixture(params=_archive_params())
def archive(request):
    """`(zip_bytes, expected)` for the synthetic archive or each file in JATOS_MCP_RESULTS_ZIP."""
    if request.param is None:
        data = _synthetic_archive()
    elif request.param == "empty-first":
        data = _empty_first_archive()
    else:
        path = request.param
        if not os.path.isfile(path):
            pytest.fail("%s names a file that does not exist: %s" % (RESULTS_ZIP_ENV, path))
        with open(path, "rb") as fh:
            data = fh.read()
    return data, _expected(data)


def test_synthetic_archive_expectations():
    """The oracle reads the synthetic archive as the docstring describes it."""
    exp = _expected(_synthetic_archive())
    assert exp["order"] == [206]
    assert exp["rows"] == {206: 81}
    assert exp["meta"] == {206: (1, "FINISHED")}


def _synthetic_zip(comp_folder: str, state: str = "FINISHED") -> bytes:
    """合成一份 results zip（測 hyphen/underscore 資料夾容忍度）。"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            f"study_result_5/{comp_folder}_9/data.txt",
            json.dumps({"data": [{"x": 1, "": "junk"}, {"x": 2}]}),
        )
        zf.writestr(
            "metadata.json",
            json.dumps({"data": [{"studyResults": [
                {"id": 5, "studyState": state, "workerId": 3}
            ]}]}),
        )
    return buf.getvalue()


# ═══════════════════════════════════════════════════════════════
# 1. _parse_data_txt
# ═══════════════════════════════════════════════════════════════

def test_parse_data_txt_dict_with_data_drops_empty_key():
    raw = json.dumps({"data": [{"": "junk-binary", "word": "cat", "correct": 1}]})
    assert server._parse_data_txt(raw)[0] == [{"word": "cat", "correct": 1}]


def test_parse_data_txt_bare_list():
    assert server._parse_data_txt(json.dumps([{"a": 1}, {"a": 2}]))[0] == [{"a": 1}, {"a": 2}]


def test_parse_data_txt_jsonl_fallback():
    rows, _ctx, bad = server._parse_data_txt('{"a":1}\n\n{"a":2}\n')
    assert rows == [{"a": 1}, {"a": 2}]
    assert bad == 0, "合法 JSONL 不得被計為壞行"


def test_parse_data_txt_non_dict_row_wrapped():
    assert server._parse_data_txt(json.dumps({"data": ["hello", 3]}))[0] == [
        {"value": "hello"}, {"value": 3}
    ]


# ═══════════════════════════════════════════════════════════════
# 2. _records_from_results_zip（合成封存或 JATOS_MCP_RESULTS_ZIP）
# ═══════════════════════════════════════════════════════════════

def test_records_from_fixture_prepends_metadata_and_drops_empty_key(archive):
    data, exp = archive
    records, result_ids, bad, _empty = server._records_from_results_zip(data)[:4]
    assert len(records) + bad == _rows_in_state(exp, ""), "每一列都須成為記錄或計入壞行"
    assert result_ids == exp["ids"]
    assert records, "封存裡沒有任何列"
    r0 = records[0]
    rid = r0["jatos_result_id"]
    assert rid == _first_rid_with_rows(exp)
    worker, state = exp["meta"].get(rid, (None, None))
    assert r0["worker_id"] == worker
    assert r0["studyState"] == state
    assert all("" not in r for r in records), "空鍵 '' 應丟棄"


def test_records_state_filter(archive):
    data, exp = archive
    all_recs, _ids, all_bad, _e = server._records_from_results_zip(data, state_filter="")[:4]
    assert len(all_recs) + all_bad == _rows_in_state(exp, "")
    for st in ALL_STATES:
        recs, ids, bad, _e = server._records_from_results_zip(data, state_filter=st)[:4]
        assert len(recs) + bad == _rows_in_state(exp, st), st
        assert ids == [r for r in exp["ids"] if exp["state"][r] == st], st
        assert all(r["studyState"] == st for r in recs), st


@pytest.mark.parametrize("comp_folder", ["comp-result", "comp_result"])
def test_records_folder_naming_hyphen_and_underscore(comp_folder):
    """JATOS 版本差異：comp-result（hyphen，本機 JATOS）vs comp_result（underscore，docs）皆須解析。"""
    records, ids, *_ = server._records_from_results_zip(_synthetic_zip(comp_folder))
    assert ids == [5]
    assert len(records) == 2
    assert records[0]["jatos_result_id"] == 5 and records[0]["worker_id"] == 3
    assert "" not in records[0]


# ═══════════════════════════════════════════════════════════════
# 3. export_jatos_results（monkeypatch httpx；CSV parity）
# ═══════════════════════════════════════════════════════════════

def _patch_resolve(monkeypatch, ok=True):
    # **kw 吸收 batch-aware-study-links 新增的 batch_id／worker_type
    monkeypatch.setattr(server, "_jatos_resolve_study", lambda u, t, s, **kw: (
        {"ok": True, "study_id": 197, "study_uuid": "U", "title": "drm",
         "run_url": "R", "jatos_gui_url": "G", "run_url_error": None} if ok else
        {"ok": False, "error": "study 999 not found", "study_id": None,
         "study_uuid": None, "run_url": None, "jatos_gui_url": None,
         "run_url_error": None}
    ))


def _patch_httpx_zip(monkeypatch, content: bytes):
    import httpx

    class _Resp:
        def __init__(self): self.content = content
        def raise_for_status(self): pass
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _Resp())


def test_export_writes_opensesame_csv(tmp_path, monkeypatch, archive):
    data, exp = archive
    _patch_resolve(monkeypatch)
    _patch_httpx_zip(monkeypatch, data)
    out = tmp_path / "drm.csv"
    res = server.export_jatos_results("http://x", "tok", "197", str(out))
    assert res["ok"] is True
    assert res["row_count"] + res["unparsed_lines"] == _rows_in_state(exp, "")
    assert res["result_count"] == len(exp["ids"])
    assert res["columns"][:3] == META_COLS
    for f in ("study_id", "study_uuid", "run_url", "jatos_gui_url"):
        assert f in res
    text = out.read_text(encoding="utf-8")
    assert text.startswith('"jatos_result_id","worker_id","studyState"')  # QUOTE_ALL + header first
    rows = list(csv.DictReader(io.StringIO(text)))
    assert len(rows) == res["row_count"]
    first = _first_rid_with_rows(exp)
    assert rows[0]["jatos_result_id"] == str(first)
    assert rows[0]["studyState"] == str(exp["meta"].get(first, (None, ""))[1] or "")


def test_main_csv_bytes(tmp_path, monkeypatch):
    """主 CSV 的格式契約：UTF-8 無 BOM、全欄雙引號、欄位取聯集、缺欄留空、來源三欄在最前。"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("metadata.json", json.dumps({"data": [{"studyResults": [
            {"id": 7, "studyState": "FINISHED", "workerId": 3,
             "componentResults": [{"id": 70, "componentId": 1}]}]}]}))
        zf.writestr("study_result_7/comp-result_70/data.txt",
                    json.dumps({"data": [{"phase": "學習", "word": "a,b"}, {"phase": "test", "rt": 512}]}))
    _patch_resolve(monkeypatch)
    _patch_httpx_zip(monkeypatch, buf.getvalue())
    out = tmp_path / "o.csv"
    assert server.export_jatos_results("http://x", "tok", "197", str(out))["ok"] is True
    assert out.read_bytes().decode("utf-8").splitlines() == [
        '"jatos_result_id","worker_id","studyState","phase","word","rt"',
        '"7","3","FINISHED","學習","a,b",""',
        '"7","3","FINISHED","test","","512"']


def test_export_state_filter_excludes(tmp_path, monkeypatch, archive):
    data, exp = archive
    absent = [st for st in ALL_STATES if st not in exp["state"].values()]
    if not absent:
        pytest.skip("封存含全部六種 studyState，沒有可排除的 state")
    _patch_resolve(monkeypatch)
    _patch_httpx_zip(monkeypatch, data)
    out = tmp_path / "none.csv"
    res = server.export_jatos_results("http://x", "tok", "197", str(out), state=absent[0])
    assert res["ok"] is True and res["row_count"] == 0


def test_export_fails_closed_on_unknown_study(tmp_path, monkeypatch):
    _patch_resolve(monkeypatch, ok=False)
    res = server.export_jatos_results("http://x", "tok", "999", str(tmp_path / "x.csv"))
    assert res["ok"] is False and "not found" in res["error"]
    assert res["study_id"] is None  # 仍帶 JATOS 欄位


def test_export_never_throws_on_http_error(tmp_path, monkeypatch):
    _patch_resolve(monkeypatch)
    import httpx

    def _boom(*a, **k):
        raise RuntimeError("connection refused")
    monkeypatch.setattr(httpx, "post", _boom)
    res = server.export_jatos_results("http://x", "tok", "197", str(tmp_path / "x.csv"))
    assert res["ok"] is False and "connection refused" in res["error"]


# ═══════════════════════════════════════════════════════════════
# 4. list_jatos_results（發現）
# ═══════════════════════════════════════════════════════════════

def test_list_results_summary(monkeypatch):
    _patch_resolve(monkeypatch)
    import httpx

    class _Resp:
        def raise_for_status(self): pass
        def json(self):
            return {"data": [{"studyResults": [
                {"id": 206, "studyState": "FINISHED", "workerId": 1},
                {"id": 207, "studyState": "STARTED", "workerId": 2},
                {"id": 208, "studyState": "FINISHED", "workerId": 1},
            ]}]}
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _Resp())
    res = server.list_jatos_results("http://x", "tok", "197")
    assert res["ok"] is True
    assert res["result_total"] == 3
    assert res["by_state"] == {"FINISHED": 2, "STARTED": 1}
    assert res["worker_count"] == 2
    assert "3 results" in res["summary"] and "FINISHED" in res["summary"]


def test_list_results_fails_closed(monkeypatch):
    _patch_resolve(monkeypatch, ok=False)
    res = server.list_jatos_results("http://x", "tok", "999")
    assert res["ok"] is False and "not found" in res["error"]


# ═══════════════════════════════════════════════════════════════
# 5. download_jatos_data prompt
# ═══════════════════════════════════════════════════════════════

def test_prompt_names_all_four_tools():
    text = download_jatos_data_prompt("")[0].content.text
    for tool in ("get_jatos_status", "list_jatos_studies", "list_jatos_results", "export_jatos_results"):
        assert tool in text, f"prompt template 應點名 {tool}"
