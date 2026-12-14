"""server 必須在它自己設定檔的啟動方式下能用（openspec: server-runs-as-its-config-launches-it）。

對應 openspec/specs/mcp-interface：
  - Requirement: The server runs under the launch method its own configuration uses

`.mcp.json` 以**腳本**啟動：`python .../src/jatos_mcp/server.py`。腳本執行時
`__package__` 為空字串，而套件目錄沒有 `__init__.py`，於是 `server.py` 裡的相對匯入
必定拋 `attempted relative import with no known parent package`。

而 pytest 把 rootdir 放進 `sys.path`，以 `import jatos_mcp.server` 的**套件語意**
載入，同樣的程式碼一切正常。**測試環境與交付環境的 import 語意不同**——688 個測試全綠，
而憑證功能在交付環境下完全不可達（BUG-019）。

⚠️ **僅載入模組不算覆蓋**：那兩處相對匯入都寫在**函式內**，所以模組載入期根本不會炸；
模組層級的檢查會通過，而每一個受影響的呼叫仍然全滅。本檔因此一律實際呼叫。

⚠️ 補 `__init__.py` 不是解——腳本啟動下仍然沒有 parent package。
"""
import importlib.util
import sys
from pathlib import Path

import pytest

SERVER_PY = (Path(__file__).resolve().parents[1]
             / "src" / "jatos_mcp" / "server.py")


@pytest.fixture(scope="module")
def script_mode_server():
    """忠實模擬 `.mcp.json`：以檔案路徑載入、模組名不含套件 ⇒ `__package__` 為空。"""
    assert SERVER_PY.is_file(), SERVER_PY
    spec = importlib.util.spec_from_file_location("server_script_mode", SERVER_PY)
    mod = importlib.util.module_from_spec(spec)
    # 腳本啟動時 Python 會把腳本所在目錄放進 sys.path；照樣補上
    pkg_dir = str(SERVER_PY.parent)
    added = pkg_dir not in sys.path
    if added:
        sys.path.insert(0, pkg_dir)
    sys.modules["server_script_mode"] = mod
    try:
        spec.loader.exec_module(mod)
        yield mod
    finally:
        sys.modules.pop("server_script_mode", None)
        if added and pkg_dir in sys.path:
            sys.path.remove(pkg_dir)


def test_script_mode_has_no_parent_package(script_mode_server):
    """前提自檢：若這裡不是空的，本檔就沒有在測它想測的東西。"""
    assert script_mode_server.__package__ in ("", None), script_mode_server.__package__


def test_credential_resolution_works_in_script_mode(script_mode_server):
    """BUG-019 的要害：這是 peer 重連後實打第一個工具就撞到的路徑。"""
    token, err = script_mode_server._resolve_jatos_token("http://x", "")

    # 沒有設定憑證來源時應得到「未設定」訊息——重點是**不得拋 ImportError**
    assert token is None
    assert err and "未設定" in err, err


def test_credentials_parser_works_in_script_mode(script_mode_server, tmp_path):
    p = tmp_path / "c.txt"
    p.write_text("- local\n  url: http://127.0.0.1:9000/\njap_X0000000000000000000000000000TEST\n",
                 encoding="utf-8")

    entries = script_mode_server._parse_credentials_file(str(p))

    assert set(entries) == {"local"}, entries


def test_package_mode_still_works():
    """回歸：套件語意下行為不變。"""
    from jatos_mcp import server as pkg_srv

    token, err = pkg_srv._resolve_jatos_token("http://x", "")
    assert token is None and err
