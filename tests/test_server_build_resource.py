"""載入中的模組是哪一版，要看得出來（openspec: server-build-is-inspectable）。

對應 openspec/specs/mcp-interface：
  - Requirement: The running server's build is inspectable

MCP server 在啟動時載入模組並持有到重連為止。修好一個 bug 之後，尚未重連的 host 會
繼續用舊程式碼回答，而**回應完全正常**——沒有錯誤、沒有警告，只是行為是修正前的。

2026-09-03 一天內因此發生兩次誤判，第二次特別難分辨：舊模組剛好處在「有 batch 驗證、
沒有 results 拒絕」的中間狀態，產生了一個**不存在於任何 commit 的行為組合**。診斷者
手上沒有任何線索指出這種可能性，而症狀越像真 bug，越沒有人會停下來問「我用的是哪一版」。

指紋取自**實際被載入的檔案內容**，不是套件 metadata——metadata 在原地編輯原始碼後
不會變，而那正是本問題的情境。
"""
import hashlib
import json
from pathlib import Path

import pytest

from jatos_mcp import server as srv


def _payload():
    raw = srv.get_server_build_resource()
    return json.loads(raw) if isinstance(raw, str) else raw


def test_resource_reports_fingerprint_and_version():
    d = _payload()

    assert d.get("fingerprint"), d
    assert "package_version" in d, d
    assert d.get("source_path"), d


def test_fingerprint_is_derived_from_file_contents():
    """指紋必須由檔案內容導出，且涵蓋整個套件（見 covered_files）而非單一檔案。"""
    d = _payload()
    src = Path(d["source_path"])
    if not src.is_file():
        pytest.skip("原始檔不可讀（已安裝套件情境）")

    h = hashlib.sha256()
    for f in sorted(src.parent.glob("*.py"), key=lambda p: p.name):
        h.update(f.name.encode("utf-8"))
        h.update(f.read_bytes())
    expected = h.hexdigest()[:12]
    assert d["fingerprint"] == expected, (
        f"回報 {d['fingerprint']}，由 {src.parent} 的 {d['covered_files']} 重算為 {expected}——"
        "兩者不同代表 server 載著與磁碟不同的程式碼"
    )


def test_different_contents_give_different_fingerprints(tmp_path):
    """演算法層級：內容不同必須指紋不同。用暫存檔驗，不動真檔。

    兩個套件放**不同目錄**：指紋涵蓋整個目錄，同目錄下的兩個檔會算出同一個值。
    """
    da, db = tmp_path / "pa", tmp_path / "pb"
    da.mkdir()
    db.mkdir()
    a = da / "server.py"
    b = db / "server.py"
    a.write_bytes(b"print(1)\n")
    b.write_bytes(b"print(2)\n")

    assert srv._source_fingerprint(str(a)) != srv._source_fingerprint(str(b))
    assert srv._source_fingerprint(str(a)) == srv._source_fingerprint(str(a))


def test_unreadable_source_is_reported_not_raised(tmp_path):
    """讀不到原始檔是資訊缺損，不得讓資源壞掉。"""
    missing = tmp_path / "nope.py"

    got = srv._source_fingerprint(str(missing))

    assert got == "unavailable", got


# ── 指紋須涵蓋整個套件 ───────────────────────────────────────

def test_covered_files_include_sibling_modules():
    """邏輯已散到 `_credentials.py`，指紋不能只看 `server.py`。"""
    d = _payload()

    covered = d.get("covered_files")
    assert covered, d
    assert "server.py" in covered
    assert "_credentials.py" in covered, covered


def _pkg(tmp_path, files):
    p = tmp_path / "pkg"
    p.mkdir(exist_ok=True)
    for name, body in files.items():
        (p / name).write_text(body, encoding="utf-8")
    return str(p / "server.py")


def test_editing_a_sibling_module_changes_the_fingerprint(tmp_path):
    """本 change 的要害：只改非主模組時，指紋必須變。

    修正前只雜湊 `server.py`，於是改 `_credentials.py` 指紋不動，
    而資源會告訴讀的人「相同 ⇒ 行為差異是真的」——指向錯的方向。
    """
    main = _pkg(tmp_path, {"server.py": "A\n", "_credentials.py": "X\n"})
    before = srv._source_fingerprint(main)

    (tmp_path / "pkg" / "_credentials.py").write_text("Y\n", encoding="utf-8")
    after = srv._source_fingerprint(main)

    assert before != after, "改了 sibling 模組，指紋卻沒變"


def test_a_new_module_is_covered_without_code_change(tmp_path):
    main = _pkg(tmp_path, {"server.py": "A\n"})
    before = srv._source_fingerprint(main)

    (tmp_path / "pkg" / "_brand_new.py").write_text("Z\n", encoding="utf-8")
    after = srv._source_fingerprint(main)

    assert before != after, "新增模組未自動納入涵蓋範圍"


def test_non_python_files_do_not_move_the_fingerprint(tmp_path):
    main = _pkg(tmp_path, {"server.py": "A\n"})
    before = srv._source_fingerprint(main)

    (tmp_path / "pkg" / "notes.txt").write_text("irrelevant\n", encoding="utf-8")

    assert srv._source_fingerprint(main) == before
