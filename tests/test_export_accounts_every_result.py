"""匯出要交代每一位受試者，篩選不得混入別的 study。

openspec: account-every-result-in-exports。封存的形狀取自本機 JATOS 3.11 的實際回應：沒有資料的 component result
在封存裡沒有任何項目；0 筆結果時 metadata.json 為 `{"apiVersion": …, "data": []}`。
"""
import csv
import io
import json
import zipfile

import httpx
import pytest

from jatos_mcp import server as srv

COLS = ["jatos_result_id", "worker_id", "studyState", "row_count", "data_status", "list_complete"]


def _sr(rid, state, comps, worker=None):
    return {"id": rid, "studyState": state, "workerId": worker or rid + 1000,
            "componentResults": [{"id": c, "componentId": cid, "componentState": state} for c, cid in comps]}


def _zip(results, files, meta="default"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for (rid, crid), rows in files.items():
            zf.writestr(f"study_result_{rid}/comp-result_{crid}/data.txt",
                        rows if isinstance(rows, str) else json.dumps({"data": rows}))
        if meta == "default":
            meta = json.dumps({"apiVersion": "1.1.0", "data": [{"studyId": 7, "studyResults": results}] if results else []})
        if meta is not None:
            zf.writestr("metadata.json", meta)
    return buf.getvalue()


# 1：兩個 component 都有資料；2：完全沒有；3：只有 component 70 有；4：有檔但只有 "["；5：ABORTED、沒有
RESULTS = [_sr(1, "FINISHED", [(11, 70), (12, 71)]), _sr(2, "FINISHED", [(21, 70)]),
           _sr(3, "FINISHED", [(31, 70), (32, 71)]), _sr(4, "STARTED", [(41, 70)]),
           _sr(5, "ABORTED", [(51, 70)])]
FILES = {(1, 11): [{"a": 1}, {"a": 2}], (1, 12): [{"b": 9}], (3, 31): [{"a": 3}], (4, 41): "["}


@pytest.fixture
def export(monkeypatch, tmp_path):
    """`export(zip, **參數)` → (回應, 主 CSV 列, 附檔列)；`export.posts` 為送出的 selector。"""
    monkeypatch.setattr(srv, "_jatos_resolve_study", lambda *a, **k: {
        "ok": True, "study_id": 7, "study_uuid": "U", "run_url": None, "jatos_gui_url": "G", "run_url_error": None})
    monkeypatch.setattr(srv, "_jatos_study_detail", lambda *a: ({"components": [{"id": 70}, {"id": 71}, {"id": 72}]}, None))
    monkeypatch.setattr(srv, "_jatos_batch_list", lambda *a: ([{"batch_id": 9}], None))

    def run(data, out=None, **kw):
        class R:
            content = data

            def raise_for_status(self):
                pass
        monkeypatch.setattr(httpx, "post", lambda u, **k: run.posts.append(k.get("params")) or R())
        out = out or tmp_path / "o.csv"
        res = srv.export_jatos_results("http://x", "tok", "7", str(out), **kw)
        side = out.with_name("o.results.csv")
        read = lambda p: list(csv.DictReader(p.open(encoding="utf-8", newline=""))) if p.exists() else None
        return res, read(out), read(side)
    run.posts = []
    return run


def _status(side):
    return {int(r["jatos_result_id"]): (r["studyState"], r["row_count"], r["data_status"], r["list_complete"]) for r in side}


def test_every_result_is_counted_and_absences_are_named_apart(export):
    res, main, _ = export(_zip(RESULTS, FILES))
    assert res["ok"] is True, res
    assert (res["result_count"], res["row_count"]) == (5, 4)
    assert res["results_without_data_file"] == [2, 5]
    assert res["results_without_rows"] == [4]
    assert res["component_results_without_data_file"] == [
        {"study_result_id": 2, "component_result_id": 21}, {"study_result_id": 3, "component_result_id": 32},
        {"study_result_id": 5, "component_result_id": 51}]
    assert res["metadata_unavailable"] is False and res["results_not_in_metadata"] == []
    assert [r["jatos_result_id"] for r in main] == ["1", "1", "1", "3"], "主 CSV 不得為沒有資料的受試者加列"


def test_companion_lists_every_result_with_its_data_status(export):
    res, _, side = export(_zip(RESULTS, FILES))
    assert res["results_csv"].endswith("o.results.csv")
    assert list(side[0]) == COLS
    assert _status(side) == {1: ("FINISHED", "3", "data", "true"), 2: ("FINISHED", "0", "no_data_file", "true"),
                             3: ("FINISHED", "1", "data", "true"), 4: ("STARTED", "0", "no_rows", "true"),
                             5: ("ABORTED", "0", "no_data_file", "true")}
    assert side[1]["worker_id"] == "1002"


def test_state_filter_covers_results_without_data(export):
    res, main, side = export(_zip(RESULTS, FILES), state="ABORTED")
    assert (res["result_count"], res["results_without_data_file"], main) == (1, [5], [])
    assert list(_status(side)) == [5]


def test_no_result_yet_is_not_unavailable_metadata(export):
    res, main, side = export(_zip([], {}))
    assert res["ok"] is True and res["result_count"] == 0 and res["metadata_unavailable"] is False
    assert main == [] and side == []


def test_an_empty_companion_still_has_its_header(export, tmp_path):
    export(_zip([], {}))
    assert next(csv.reader((tmp_path / "o.results.csv").open(encoding="utf-8"))) == COLS


@pytest.mark.parametrize("meta", [None, "{not json", '"text"', '{"error": "x"}', '{"data": {"a": 1}}',
                                  '{"data": [{"studyResults": 5}]}', '{"data": [{"studyResults": [{"id": null}]}]}',
                                  '{"data": [7]}'])
def test_unusable_metadata_exports_the_rows_and_says_so(export, meta):
    res, main, side = export(_zip(RESULTS, FILES, meta=meta))
    assert res["ok"] is True and res["metadata_unavailable"] is True
    assert len(main) == 4 and res["result_count"] == 3
    assert {r["list_complete"] for r in side} == {"false"}


@pytest.mark.parametrize("kw", [{"state": "FINISHED"}, {"component_id": "70"}])
def test_a_filter_that_cannot_be_applied_is_refused(export, kw):
    res, main, side = export(_zip(RESULTS, FILES, meta=None), **kw)
    assert res["ok"] is False and "metadata.json" in res["error"]
    assert main is None and side is None, "拒絕時不得寫檔"


def test_neither_metadata_nor_data_is_refused(export):
    res, main, side = export(_zip(RESULTS, {}, meta=None))
    assert res["ok"] is False and "metadata.json" in res["error"] and main is None and side is None


def test_data_of_an_unlisted_result_is_reported(export):
    res, main, side = export(_zip([], {(8, 81): [{"a": 1}]}))
    assert res["ok"] is True and res["results_not_in_metadata"] == [8]
    assert res["result_count"] == 1 and len(main) == 1
    assert _status(side) == {8: ("", "1", "data", "false")}


def test_an_unlisted_result_is_reported_but_not_exported_under_a_filter(export):
    res, main, side = export(_zip(RESULTS[:1], {**{k: v for k, v in FILES.items() if k[0] == 1}, (8, 81): [{"a": 1}]}),
                             state="FINISHED")
    assert res["results_not_in_metadata"] == [8] and {r["jatos_result_id"] for r in main} == {"1"}
    assert _status(side) == {1: ("FINISHED", "3", "data", "false")}


def test_data_of_an_unlisted_component_result_is_reported_not_attributed(export):
    z = _zip(RESULTS[:1], {(1, 11): [{"a": 1}], (1, 12): [{"b": 9}], (1, 99): [{"c": 5}]})
    res, main, _ = export(z)
    assert res["results_not_in_metadata"] == [1] and len(main) == 3
    res, main, _ = export(z, component_id="71")
    assert res["results_not_in_metadata"] == [1] and [r["b"] for r in main] == ["9"]


def test_component_filter_is_applied_here_and_not_sent(export):
    res, main, side = export(_zip(RESULTS, FILES), component_id="71")
    assert export.posts == [{"studyUuid": "U"}], "JATOS 對 selector 取聯集，componentId 不得送出"
    assert [(r["jatos_result_id"], r["b"]) for r in main] == [("1", "9")]
    assert res["columns"] == ["jatos_result_id", "worker_id", "studyState", "b"]
    assert res["result_count"] == 2 and res["results_without_data_file"] == [3]
    assert _status(side) == {1: ("FINISHED", "1", "data", "true"), 3: ("FINISHED", "0", "no_data_file", "true")}


def test_component_filter_keeps_the_batch_selector(export):
    export(_zip(RESULTS, FILES), component_id="71", batch_id="9")
    assert export.posts == [{"batchId": "9"}]


def test_a_component_of_another_study_is_refused_before_the_request(export):
    res, main, _ = export(_zip(RESULTS, FILES), component_id="418")
    assert res["ok"] is False and "418" in res["error"]
    assert export.posts == [] and main is None


def test_component_ownership_that_cannot_be_checked_is_refused(export, monkeypatch):
    monkeypatch.setattr(srv, "_jatos_study_detail", lambda *a: (None, "boom"))
    res, *_ = export(_zip(RESULTS, FILES), component_id="70")
    assert res["ok"] is False and "boom" in res["error"] and export.posts == []


def test_component_filter_needs_component_results_in_the_metadata(export):
    meta = json.dumps({"data": [{"studyResults": [{"id": 1, "studyState": "FINISHED", "workerId": 1}]}]})
    res, main, _ = export(_zip(None, {(1, 11): [{"a": 1}]}, meta=meta), component_id="70")
    assert res["ok"] is False and main is None


def test_the_output_directory_is_created(export, tmp_path):
    out = tmp_path / "new" / "deep" / "o.csv"
    res, main, side = export(_zip(RESULTS, FILES), out=out)
    assert res["ok"] is True and len(main) == 4 and len(side) == 5


def test_an_unrelated_file_at_the_companion_path_is_kept(export, tmp_path):
    other = tmp_path / "o.results.csv"
    other.write_text("subject,score\n1,2\n", "utf-8")
    export.posts.clear()
    res = srv.export_jatos_results("http://x", "tok", "7", str(tmp_path / "o.csv"))
    assert res["ok"] is False and "o.results.csv" in res["error"]
    assert export.posts == []
    assert other.read_text("utf-8") == "subject,score\n1,2\n" and not (tmp_path / "o.csv").exists()


def test_a_repeated_export_replaces_its_own_companion(export):
    export(_zip(RESULTS, FILES))
    res, _, side = export(_zip(RESULTS[:1], {(1, 11): [{"a": 1}]}))
    assert res["ok"] is True and len(side) == 1


@pytest.mark.parametrize("blocked", ["o.csv", "o.results.csv"])
def test_a_file_that_cannot_be_written_is_not_success(export, tmp_path, blocked):
    export(_zip(RESULTS, FILES), out=tmp_path / "warm" / "o.csv")  # 備妥 httpx 替身
    (tmp_path / blocked).mkdir()
    res = srv.export_jatos_results("http://x", "tok", "7", str(tmp_path / "o.csv"))
    assert res["ok"] is False and blocked in res["error"]


def test_out_csv_is_required(export):
    res = srv.export_jatos_results("http://x", "tok", "7", "")
    assert res["ok"] is False and "out_csv" in res["error"] and export.posts == []
