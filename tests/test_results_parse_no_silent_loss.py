"""解析失敗不得無聲，未完成不等於殘缺（openspec: parse-results-without-silent-loss，BUG-016）。

對應 openspec/specs/experiment-data：
  - Requirement: Result payloads parse in both shapes JATOS stores
  - Requirement: Unparsable content is counted and reported, never dropped in silence
  - Requirement: Result context is exported, and its absence is not an error

JATOS 的 `data.txt` 有兩種形態：

1. 走完並按「結束」→ 單行的 `{"data": [...], "context": {...}}`。
2. 沒按「結束」→ **未封閉的 JSON 陣列**：每列一行、開頭 `[{`、每行結尾逗號、
   **結尾沒有 `]`**。osweb 是逐列即時送回伺服器的，沒有 `endStudy` 就沒有收尾。

形態 2 讓整份 `json.loads` 在最後一行炸掉，退到 JSONL 逐行解析時每一行又都因結尾
那個逗號而失敗，而失敗分支是 `except Exception: continue`——**181 行靜默消失**。
真檔實測：四筆 result 共 770 列，我們只給 354 列，流失 54%，而 `ok: true`、
`row_count` 是個看起來完全正常的數字。

**未完成 ≠ 殘缺**：真檔裡有一筆 235 列的完整資料（整份問卷一列不缺），只是受試者
停在完成頁沒按按鈕。parser 不得假設走退路的內容是碎片。

**`context` 只有 FINISHED 才有**（外層 envelope 是 `endStudy` 時才包上去的），
所以缺 `screen_*`／`browser_*` 不是資料異常——據此排除受試者，剛好排除掉所有
中途離開的人，那是選擇性偏誤不是品質篩選。

fixture 為合成：真檔（peer repo 的 `jatos_raw_20260903_study28279.zip`，106 KB）
另以唯讀方式驗過一次，但不收進 repo。
"""
import csv
import io
import json
import zipfile

import pytest

from jatos_mcp import server as srv

CONTEXT = {
    "browser": {"name": "Netscape", "version": "5.0 (Windows NT 10.0) HeadlessChrome/147"},
    "date": {"startdate": "03-09-26", "starttime": "12:20:21"},
    "screen": {"width": 1280, "height": 900, "availableWidth": 1280},
    "system": {"os": "Win32"},
    "jatosVersion": "3.10.4",
}


def _rows(n, phase, start=0):
    return [{"phase": phase, "idx": start + i, "resp": "a"} for i in range(n)]


def _finished_blob(rows):
    """按了結束：單行 envelope。"""
    return json.dumps({"data": rows, "context": CONTEXT}, ensure_ascii=False)


def _unterminated_blob(rows):
    """沒按結束：未封閉陣列，每列一行、行尾逗號、無收尾 `]`。"""
    out = []
    for i, r in enumerate(rows):
        line = json.dumps(r, ensure_ascii=False)
        out.append(("[" if i == 0 else "") + line + ",")
    return "\n".join(out) + "\n"


def _zip_bytes(results):
    """results: [(rid, state, blob)] → 一份 results zip（含 metadata.json）。"""
    buf = io.BytesIO()
    meta = {"data": [{"studyResults": [
        {"id": rid, "workerId": 900 + rid, "studyState": st} for rid, st, _ in results]}]}
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("metadata.json", json.dumps(meta, ensure_ascii=False))
        for rid, _, blob in results:
            zf.writestr(f"study_result_{rid}/comp-result_{rid}/data.txt", blob)
    return buf.getvalue()


# ── 形態 2 必須解得出來 ──────────────────────────────────────

def test_unterminated_array_yields_every_record():
    blob = _unterminated_blob(_rows(181, "color_card"))
    recs, *_ = srv._records_from_results_zip(_zip_bytes([(1238353, "DATA_RETRIEVED", blob)]))

    assert len(recs) == 181, f"未封閉陣列只解出 {len(recs)} 列"


def test_enveloped_shape_unchanged():
    """既有形態行為不得改變。"""
    blob = _finished_blob(_rows(177, "shape_card"))
    recs, *_ = srv._records_from_results_zip(_zip_bytes([(1238350, "FINISHED", blob)]))

    assert len(recs) == 177
    assert {r["phase"] for r in recs} == {"shape_card"}


def test_complete_but_unfinished_result_exported_in_full():
    """235 列完整資料只是沒按按鈕——不得因 state 就少給或標記為 partial。"""
    blob = _unterminated_blob(_rows(235, "color_card"))
    recs, *_ = srv._records_from_results_zip(_zip_bytes([(1238354, "DATA_RETRIEVED", blob)]))

    assert len(recs) == 235
    assert all(r["studyState"] == "DATA_RETRIEVED" for r in recs)


def test_mixed_archive_totals(tmp_path, monkeypatch):
    """真檔的形狀：兩筆 FINISHED ＋兩筆未完成 = 770 列，不是 354。"""
    zb = _zip_bytes([
        (1238350, "FINISHED", _finished_blob(_rows(177, "a"))),
        (1238352, "FINISHED", _finished_blob(_rows(177, "a"))),
        (1238353, "DATA_RETRIEVED", _unterminated_blob(_rows(181, "b"))),
        (1238354, "DATA_RETRIEVED", _unterminated_blob(_rows(235, "b"))),
    ])
    recs, *_ = srv._records_from_results_zip(zb)

    assert len(recs) == 770, f"只解出 {len(recs)} 列（應為 770）"


# ── 壞行要計數、零列的 result 要指名 ─────────────────────────

def test_unparsable_lines_are_counted():
    good = _unterminated_blob(_rows(5, "a")).splitlines()
    blob = "\n".join(good[:3] + ["{this is not json,", "also junk,"] + good[3:]) + "\n"
    recs, _ids, bad, empty = srv._records_from_results_zip(_zip_bytes([(1, "STARTED", blob)]))[:4]

    assert bad == 2, f"壞行計數為 {bad}"
    assert len(recs) == 5, "其餘列仍須寫出"
    assert empty == [], empty


@pytest.mark.parametrize("raw", ["[", "[\n", "]", "[\n]\n", " [ \n"])
def test_bare_array_shell_is_not_a_bad_line(raw):
    """受試者在第一個 trial 前離開：data.txt 只有 `[`。那是陣列外殼，不是遺失的資料；
    計成壞行會讓 `unparsed_lines` 等於空 result 數，誇大資料流失（真實結果檔實測）。"""
    assert srv._parse_data_txt(raw) == ([], None, 0)


def test_shell_only_result_is_empty_not_bad():
    zb = _zip_bytes([(11, "FINISHED", _finished_blob(_rows(3, "a"))), (22, "STARTED", "[")])
    recs, _ids, bad, empty = srv._records_from_results_zip(zb)[:4]
    assert len(recs) == 3
    assert bad == 0
    assert empty == [22], empty


def test_result_with_zero_rows_is_named():
    """回報一筆卻一列都沒進來，比省略它更糟——呼叫端被告知資料在裡面。"""
    zb = _zip_bytes([
        (11, "FINISHED", _finished_blob(_rows(3, "a"))),
        (22, "FAIL", "\n"),
    ])
    recs, ids, _bad, empty = srv._records_from_results_zip(zb)[:4]

    assert len(recs) == 3
    assert 22 in empty, empty
    assert 11 not in empty, empty


def test_clean_archive_reports_zero_not_omitted():
    zb = _zip_bytes([(1, "FINISHED", _finished_blob(_rows(4, "a")))])
    _recs, _ids, bad, empty = srv._records_from_results_zip(zb)[:4]

    assert bad == 0
    assert empty == []


def test_export_response_surfaces_the_counts(tmp_path, monkeypatch):
    good = _unterminated_blob(_rows(4, "a")).splitlines()
    blob = "\n".join(good[:2] + ["not json,"] + good[2:]) + "\n"
    zb = _zip_bytes([(7, "DATA_RETRIEVED", blob), (8, "FAIL", "\n")])

    monkeypatch.setattr(srv, "_jatos_resolve_study", lambda u, t, s, **k: {
        "ok": True, "study_id": 1, "study_uuid": "U", "title": "t",
        "run_url": None, "jatos_gui_url": None, "run_url_error": None})

    class _R:
        status_code = 200
        content = zb

        def raise_for_status(self):
            pass

    import httpx
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _R())
    out = tmp_path / "o.csv"
    res = srv.export_jatos_results("http://x", "tok", "1", str(out))

    assert res["ok"] is True
    assert res["unparsed_lines"] == 1, res
    assert res["results_without_rows"] == [8], res


# ── context ──────────────────────────────────────────────────

def test_context_is_flattened_into_each_row():
    blob = _finished_blob(_rows(3, "a"))
    recs, *_ = srv._records_from_results_zip(_zip_bytes([(1, "FINISHED", blob)]))

    assert all(r.get("screen_width") == 1280 for r in recs), recs[0]
    assert all(r.get("date_starttime") == "12:20:21" for r in recs)
    assert all(r.get("jatosVersion") == "3.10.4" for r in recs)


def test_missing_context_is_not_an_error():
    """沒按結束的 result 沒有 context——不得報錯，也不得因此被視為異常。"""
    blob = _unterminated_blob(_rows(3, "a"))
    recs, _ids, bad, empty = srv._records_from_results_zip(_zip_bytes([(1, "DATA_RETRIEVED", blob)]))[:4]

    assert len(recs) == 3
    assert bad == 0 and empty == []
    assert "screen_width" not in recs[0]


def test_context_can_be_disabled():
    blob = _finished_blob(_rows(2, "a"))
    recs, *_ = srv._records_from_results_zip(
        _zip_bytes([(1, "FINISHED", blob)]), include_context=False)

    assert all("screen_width" not in r for r in recs)


def test_csv_header_carries_context_columns(tmp_path, monkeypatch):
    zb = _zip_bytes([(1, "FINISHED", _finished_blob(_rows(2, "a")))])
    monkeypatch.setattr(srv, "_jatos_resolve_study", lambda u, t, s, **k: {
        "ok": True, "study_id": 1, "study_uuid": "U", "title": "t",
        "run_url": None, "jatos_gui_url": None, "run_url_error": None})

    class _R:
        status_code = 200
        content = zb

        def raise_for_status(self):
            pass

    import httpx
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _R())
    out = tmp_path / "o.csv"
    srv.export_jatos_results("http://x", "tok", "1", str(out))

    header = next(csv.reader(io.StringIO(out.read_text("utf-8"))))
    assert header[:3] == list(srv._JATOS_RESULT_META_COLS)
    assert "screen_width" in header, header
