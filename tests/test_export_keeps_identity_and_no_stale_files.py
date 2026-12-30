"""匯出不得讓腳本變數頂替 JATOS 的識別欄，也不得把上次匯出的檔案留在新的索引旁邊。

openspec: keep-result-identity-and-refuse-stale-files。
"""
import csv
import io
import json
import zipfile

import httpx
import pytest

from jatos_mcp import server as srv
from jatos_mcp.results_archive import ArchiveRefused, unpack_results_archive

META_COLS = ["jatos_result_id", "worker_id", "studyState"]


def _zip(results, meta=True):
    """`{result id: (state, data 列, context)}` → 結果封存；worker id 為 result id + 1000。"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for rid, (_state, rows, ctx) in results.items():
            zf.writestr(f"study_result_{rid}/comp-result_{rid * 10}/data.txt",
                        json.dumps({"data": rows, **({"context": ctx} if ctx else {})}))
        if meta:
            zf.writestr("metadata.json", json.dumps({"data": [{"studyId": 7, "studyResults": [
                {"id": rid, "studyState": state, "workerId": rid + 1000,
                 "componentResults": [{"id": rid * 10, "componentId": 70}]}
                for rid, (state, _rows, _ctx) in results.items()]}]}))
    return buf.getvalue()


@pytest.fixture
def server(monkeypatch):
    """`server(zip)`：之後的匯出都會收到這份封存。"""
    monkeypatch.setattr(srv, "_jatos_resolve_study", lambda *a, **k: {
        "ok": True, "study_id": 7, "study_uuid": "U", "run_url": None, "jatos_gui_url": "G", "run_url_error": None})
    monkeypatch.setattr(srv, "_jatos_study_detail", lambda *a: ({"components": [{"id": 70, "title": "Task"}]}, None))

    def answer(data):
        class R:
            content = data

            def raise_for_status(self):
                pass
        monkeypatch.setattr(httpx, "post", lambda *a, **k: R())
    return answer


@pytest.fixture
def export(server, tmp_path):
    def run(data, **kw):
        server(data)
        out = tmp_path / "o.csv"
        res = srv.export_jatos_results("http://x", "tok", "7", str(out), **kw)
        with out.open(encoding="utf-8", newline="") as f:
            return res, list(csv.DictReader(f))
    return run


# ── 識別欄 ──────────────────────────────────────────────────────────────────

def test_script_variables_do_not_replace_the_jatos_columns(export):
    res, rows = export(_zip({1: ("FINISHED", [{"worker_id": "P01", "studyState": "done", "jatos_result_id": 999, "rt": 5}], None),
                             2: ("STARTED", [{"rt": 6}], None)}))
    assert res["ok"] is True, res
    assert [[r[c] for c in META_COLS] for r in rows] == [["1", "1001", "FINISHED"], ["2", "1002", "STARTED"]]
    # 腳本自己記的值也是資料，不得丟棄
    assert [r["script_worker_id"] for r in rows] == ["P01", ""]
    assert (rows[0]["script_studyState"], rows[0]["script_jatos_result_id"]) == ("done", "999")
    assert res["renamed_columns"] == {c: f"script_{c}" for c in META_COLS}
    assert res["columns"][:3] == META_COLS and len(set(res["columns"])) == len(res["columns"])


def test_a_context_value_does_not_replace_them_either(export):
    res, rows = export(_zip({1: ("FINISHED", [{"rt": 5}], {"worker_id": "from context"})}))
    assert (rows[0]["worker_id"], rows[0]["script_worker_id"]) == ("1001", "from context")
    assert res["renamed_columns"] == {"worker_id": "script_worker_id"}


def test_the_new_name_does_not_replace_another_variable(export):
    """只有第二筆結果用了 script_worker_id，第一筆也必須避開它，否則同一欄混了兩個變數。"""
    res, rows = export(_zip({1: ("FINISHED", [{"worker_id": "P01"}], None),
                             2: ("FINISHED", [{"script_worker_id": "other"}], None)}))
    assert res["renamed_columns"] == {"worker_id": "script_script_worker_id"}
    assert [(r["script_worker_id"], r["script_script_worker_id"]) for r in rows] == [("", "P01"), ("other", "")]


def test_without_metadata_the_script_value_is_not_passed_off_as_the_worker(export):
    res, rows = export(_zip({1: ("FINISHED", [{"worker_id": "P01"}], None)}, meta=False))
    assert res["metadata_unavailable"] is True
    assert (rows[0]["worker_id"], rows[0]["script_worker_id"]) == ("", "P01")


def test_nothing_is_renamed_when_no_name_clashes(export):
    res, rows = export(_zip({1: ("FINISHED", [{"rt": 5, "Worker_ID": "x"}], None)}))
    assert res["renamed_columns"] == {} and list(rows[0]) == [*META_COLS, "rt", "Worker_ID"]


# ── 上次的檔案 ──────────────────────────────────────────────────────────────

TWO = {1: ("FINISHED", [{"a": 1}], None), 2: ("STARTED", [{"a": 2}], None)}


def _snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_a_narrower_export_into_the_same_folder_is_refused_and_changes_nothing(server, tmp_path):
    server(_zip(TWO))
    out = tmp_path / "raw"
    assert srv.export_jatos_result_files("http://x", "tok", "7", str(out))["ok"] is True
    before = _snapshot(out)
    res = srv.export_jatos_result_files("http://x", "tok", "7", str(out), state="FINISHED")
    assert res["ok"] is False and "study_result_2" in res["error"] and "out_dir" in res["error"]
    assert _snapshot(out) == before


def test_an_uploaded_file_left_from_before_is_found_too(tmp_path):
    stale = tmp_path / "study_result_1/comp-result_10/files/voice.webm"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"old")
    with pytest.raises(ArchiveRefused, match="voice.webm"):
        unpack_results_archive(_zip(TWO), tmp_path)
    assert _snapshot(tmp_path) == {"study_result_1/comp-result_10/files/voice.webm": b"old"}


def test_refreshing_a_folder_with_more_results_still_works(tmp_path):
    unpack_results_archive(_zip({1: TWO[1]}), tmp_path)
    s = unpack_results_archive(_zip(TWO), tmp_path)
    assert s["study_result_count"] == 2
    on_disk = {p for p in _snapshot(tmp_path) if p.startswith("study_result_")}
    assert on_disk == {r["data_file"] for r in json.loads((tmp_path / "index.json").read_text("utf-8"))}


def test_other_files_in_the_folder_are_left_alone(tmp_path):
    (tmp_path / "notes.txt").write_text("mine", "utf-8")
    seen_in_finder = tmp_path / "study_result_1/comp-result_10/.DS_Store"
    seen_in_finder.parent.mkdir(parents=True)
    seen_in_finder.write_bytes(b"")
    assert unpack_results_archive(_zip(TWO), tmp_path)["study_result_count"] == 2
    assert (tmp_path / "notes.txt").read_text("utf-8") == "mine"
