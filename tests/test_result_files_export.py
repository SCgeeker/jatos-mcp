"""export_jatos_result_files / results_archive: results unpacked as they are (tasks section 7)."""
import csv
import io
import json
import zipfile

import pytest

from jatos_mcp import server as srv
from jatos_mcp.results_archive import ArchiveRefused, unpack_results_archive


def archive(extra=None, states=("FINISHED", "STARTED")):
    """Two study results of a two-component study: JSON data, CSV data, one uploaded file."""
    meta = {"apiVersion": "1.1.0", "data": [{"studyId": 7, "studyResults": [
        {"id": 31, "studyState": states[0], "workerId": 5, "workerType": "GeneralMultiple",
         "batchId": 9, "groupId": None, "componentResults": [
             {"id": 101, "componentId": 70, "componentUuid": "u-consent", "componentState": "FINISHED"},
             {"id": 102, "componentId": 71, "componentUuid": "u-task", "componentState": "FINISHED"}]},
        {"id": 32, "studyState": states[1], "workerId": 6, "workerType": "GeneralMultiple",
         "batchId": 9, "groupId": None, "componentResults": [
             {"id": 103, "componentId": 70, "componentUuid": "u-consent", "componentState": "FINISHED"},
             {"id": 104, "componentId": 71, "componentUuid": "u-task", "componentState": "STARTED"}]},
    ]}]}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("metadata.json", json.dumps(meta))
        zf.writestr("study_result_31/comp-result_101/data.txt", '{"consent": true}')
        zf.writestr("study_result_31/comp-result_102/data.txt", "rt,correct\n412,1\n388,0\n")
        zf.writestr("study_result_31/comp-result_102/files/voice.webm", b"\x1aE\xdf\xa3 not really audio")
        zf.writestr("study_result_32/comp_result_103/data.txt", "free text, not JSON at all")
        for name, data in (extra or {}).items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_data_and_files_are_written_unchanged(tmp_path):
    s = unpack_results_archive(archive(), tmp_path / "out")
    out = tmp_path / "out"
    assert (out / "study_result_31/comp-result_101/data.txt").read_text() == '{"consent": true}'
    assert (out / "study_result_31/comp-result_102/data.txt").read_text() == "rt,correct\n412,1\n388,0\n"
    assert (out / "study_result_31/comp-result_102/files/voice.webm").read_bytes().startswith(b"\x1aE\xdf\xa3")
    assert (out / "study_result_32/comp_result_103/data.txt").read_text() == "free text, not JSON at all"
    assert s["study_result_count"] == 2 and s["component_result_count"] == 4
    assert s["data_file_count"] == 3 and s["uploaded_file_count"] == 1
    assert json.loads((out / "metadata.json").read_text())["apiVersion"] == "1.1.0"


def test_index_names_the_component_of_every_result(tmp_path):
    unpack_results_archive(archive(), tmp_path / "out", component_titles={70: "Consent", 71: "Task"})
    index = json.loads((tmp_path / "out" / "index.json").read_text("utf-8"))
    by = {r["component_result_id"]: r for r in index}
    assert by[101]["component_id"] == 70 and by[101]["component_title"] == "Consent"
    assert by[102]["component_uuid"] == "u-task" and by[102]["component_title"] == "Task"
    assert by[102]["files"] == [{"path": "study_result_31/comp-result_102/files/voice.webm", "bytes": 21}]
    assert by[103]["study_result_id"] == 32 and by[103]["worker_id"] == 6
    assert by[103]["study_state"] == "STARTED"
    rows = list(csv.DictReader((tmp_path / "out" / "index.csv").open(encoding="utf-8")))
    assert len(rows) == 4 and rows[1]["files"].endswith("voice.webm")
    assert rows[3]["component_result_id"] == "104" and rows[3]["component_title"] == "Task"
    assert rows[3]["data_file"] == "" and rows[3]["files"] == ""
    assert by[104]["data_file"] is None and by[104]["files"] == []


def test_component_result_without_any_content_is_reported(tmp_path):
    s = unpack_results_archive(archive(), tmp_path / "out")
    assert s["component_results_without_content"] == [{"study_result_id": 32, "component_result_id": 104}]


def test_state_filter_keeps_only_that_state(tmp_path):
    s = unpack_results_archive(archive(), tmp_path / "out", state_filter="FINISHED")
    assert s["study_result_count"] == 1 and s["skipped_by_state"] == 1
    assert not (tmp_path / "out" / "study_result_32").exists()
    assert s["component_results_without_content"] == []


def _with_metadata(meta):
    src, buf = zipfile.ZipFile(io.BytesIO(archive())), io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for n in src.namelist():
            if n != "metadata.json":
                zf.writestr(n, src.read(n))
        if meta is not None:
            zf.writestr("metadata.json", meta)
    return buf.getvalue()


def test_a_study_result_without_any_content_is_named(tmp_path):
    meta = json.loads(zipfile.ZipFile(io.BytesIO(archive())).read("metadata.json"))
    meta["data"][0]["studyResults"].append({"id": 33, "studyState": "ABORTED", "workerId": 8, "componentResults": [
        {"id": 105, "componentId": 70, "componentUuid": "u-consent", "componentState": "ABORTED"}]})
    s = unpack_results_archive(_with_metadata(json.dumps(meta)), tmp_path / "out")
    assert s["study_results_without_content"] == [33] and s["study_result_count"] == 3
    assert s["metadata_unavailable"] is False


@pytest.mark.parametrize("meta", [None, "{broken", '{"error": 1}'])
def test_unusable_metadata_is_reported_and_a_state_filter_refused(tmp_path, meta):
    s = unpack_results_archive(_with_metadata(meta), tmp_path / "out")
    assert s["metadata_unavailable"] is True and s["component_result_count"] == 3
    with pytest.raises(ArchiveRefused, match="metadata.json"):
        unpack_results_archive(_with_metadata(meta), tmp_path / "other", state_filter="FINISHED")
    assert not (tmp_path / "other").exists()


def test_data_of_an_unlisted_result_is_reported(tmp_path):
    s = unpack_results_archive(_with_metadata('{"data": []}'), tmp_path / "out")
    assert s["results_not_in_metadata"] == [31, 32] and s["metadata_unavailable"] is False


@pytest.mark.parametrize("bad", ["../escape.txt", "study_result_1/comp-result_1/../../../x", "/abs.txt"])
def test_entry_outside_the_output_directory_refuses_the_archive(tmp_path, bad):
    with pytest.raises(ArchiveRefused):
        unpack_results_archive(archive({bad: "x"}), tmp_path / "out")
    assert not (tmp_path / "escape.txt").exists()
    assert not (tmp_path / "out").exists(), "nothing is written when the archive is refused"


def test_not_a_zip_is_refused(tmp_path):
    with pytest.raises(ArchiveRefused):
        unpack_results_archive(b"<html>error page</html>", tmp_path / "out")


def test_unrecognised_entries_are_listed_not_written(tmp_path):
    s = unpack_results_archive(archive({"notes/readme.txt": "x"}), tmp_path / "out")
    assert s["unrecognised_entries"] == ["notes/readme.txt"]
    assert not (tmp_path / "out" / "notes").exists()


# ── the tool ────────────────────────────────────────────────────────────────

def _patch(monkeypatch, content, ok=True, posts=None):
    monkeypatch.setattr(srv, "_jatos_resolve_study", lambda u, t, s, **kw: (
        {"ok": True, "study_id": 7, "study_uuid": "uuid-7", "run_url": None,
         "jatos_gui_url": "http://x/jatos/user#study/7", "title": "t"} if ok else
        {"ok": False, "error": "study 'nope' not found on server", "study_id": None,
         "study_uuid": None, "run_url": None, "jatos_gui_url": None}))
    monkeypatch.setattr(srv, "_jatos_study_detail", lambda u, t, sid: (
        {"components": [{"id": 70, "title": "Consent"}, {"id": 71, "title": "Task"}]}, None))
    import httpx

    class _Resp:
        def __init__(self): self.content = content
        def raise_for_status(self): pass

    def post(url, **k):
        if posts is not None:
            posts.append((url, k.get("params")))
        return _Resp()
    monkeypatch.setattr(httpx, "post", post)


def test_tool_unpacks_and_returns_jatos_fields(tmp_path, monkeypatch):
    posts = []
    _patch(monkeypatch, archive(), posts=posts)
    res = srv.export_jatos_result_files("http://x/", "tok", "7", str(tmp_path / "out"))
    assert res["ok"] is True, res
    assert res["component_result_count"] == 4 and res["uploaded_file_count"] == 1
    for f in ("study_id", "study_uuid", "run_url", "jatos_gui_url"):
        assert f in res
    assert posts == [("http://x/jatos/api/v1/results", {"studyUuid": "uuid-7"})]
    index = json.loads((tmp_path / "out" / "index.json").read_text("utf-8"))
    assert {r["component_title"] for r in index} == {"Consent", "Task"}


def test_tool_requires_out_dir_and_fails_closed_on_unknown_study(tmp_path, monkeypatch):
    _patch(monkeypatch, archive(), ok=False)
    assert srv.export_jatos_result_files("http://x", "tok", "7", "")["ok"] is False
    res = srv.export_jatos_result_files("http://x", "tok", "nope", str(tmp_path / "o"))
    assert res["ok"] is False and "not found" in res["error"] and res["study_id"] is None


def test_tool_never_throws(tmp_path, monkeypatch):
    _patch(monkeypatch, archive())
    import httpx
    monkeypatch.setattr(httpx, "post", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("connection refused")))
    res = srv.export_jatos_result_files("http://x", "tok", "7", str(tmp_path / "o"))
    assert res["ok"] is False and "connection refused" in res["error"]


def test_tool_refuses_a_batch_of_another_study(tmp_path, monkeypatch):
    posts = []
    _patch(monkeypatch, archive(), posts=posts)
    monkeypatch.setattr(srv, "_jatos_batch_list", lambda u, t, sid: ([{"batch_id": 9}], None))
    res = srv.export_jatos_result_files("http://x", "tok", "7", str(tmp_path / "o"), batch_id="14")
    assert res["ok"] is False and posts == [], "no results are requested for a foreign batch"
