"""add-jatos-results-export §2 — 從 JATOS 下載 results zip → OpenSesame 格式 CSV，
＋ list_jatos_results 發現工具 ＋ download_jatos_data prompt。

對應規範：openspec/changes/add-jatos-results-export（design D1–D6）。
真機接觸點已由 tests/fixtures/jatos_results_drm.zip（自 local JATOS drm study 197 擷取，
1 個 FINISHED study_result=206、81 列、含空鍵 "" 與異質列）鎖定；CI 免伺服器。

doc-grounded 精修（JATOS_docs Results-Archive-ZIP schema）：
- zip 資料夾 study_result_<x>/comp[-_]result_<y>/data.txt（hyphen 或 underscore 皆須容忍）；
- studyState 有 6 種（PRE/STARTED/DATA_RETRIEVED/FINISHED/ABORTED/FAIL）；
- metadata.json 的 studyResults[].{id, studyState, workerId} 為 join 權威來源。
"""
import csv
import io
import json
import zipfile

import pytest

from jatos_mcp import server
from jatos_mcp.server import download_jatos_data_prompt

META_COLS = ["jatos_result_id", "worker_id", "studyState"]


def _fixture_bytes() -> bytes:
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
# 2. _records_from_results_zip（真機 fixture）
# ═══════════════════════════════════════════════════════════════

def test_records_from_fixture_prepends_metadata_and_drops_empty_key():
    records, result_ids, _bad, _empty = server._records_from_results_zip(_fixture_bytes())
    assert len(records) == 81
    assert result_ids == [206]
    r0 = records[0]
    assert r0["jatos_result_id"] == 206
    assert r0["worker_id"] == 1
    assert r0["studyState"] == "FINISHED"
    assert "" not in r0, "空鍵 '' 應丟棄"


def test_records_state_filter():
    all_recs, *_ = server._records_from_results_zip(_fixture_bytes(), state_filter="")
    fin_recs, fin_ids, *_ = server._records_from_results_zip(_fixture_bytes(), state_filter="FINISHED")
    abort_recs, abort_ids, *_ = server._records_from_results_zip(_fixture_bytes(), state_filter="ABORTED")
    assert len(all_recs) == len(fin_recs) == 81
    assert fin_ids == [206]
    assert abort_recs == [] and abort_ids == []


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


def test_export_writes_opensesame_csv(tmp_path, monkeypatch):
    _patch_resolve(monkeypatch)
    _patch_httpx_zip(monkeypatch, _fixture_bytes())
    out = tmp_path / "drm.csv"
    res = server.export_jatos_results("http://x", "tok", "197", str(out))
    assert res["ok"] is True
    assert res["row_count"] == 81
    assert res["result_count"] == 1
    assert res["columns"][:3] == META_COLS
    for f in ("study_id", "study_uuid", "run_url", "jatos_gui_url"):
        assert f in res
    text = out.read_text(encoding="utf-8")
    assert text.startswith('"jatos_result_id","worker_id","studyState"')  # QUOTE_ALL + header first
    rows = list(csv.DictReader(io.StringIO(text)))
    assert len(rows) == 81
    assert rows[0]["studyState"] == "FINISHED" and rows[0]["jatos_result_id"] == "206"


def test_export_state_filter_excludes(tmp_path, monkeypatch):
    _patch_resolve(monkeypatch)
    _patch_httpx_zip(monkeypatch, _fixture_bytes())
    out = tmp_path / "none.csv"
    res = server.export_jatos_results("http://x", "tok", "197", str(out), state="ABORTED")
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
