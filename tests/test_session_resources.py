"""§4 session-introspection resources：osexp://{handle}/... + jatos://studies。

對應 openspec change `add-mcp-resources-prompts` §4 tasks (4.1 RED / 4.2 GREEN / 4.3 mirror)。
resource 鏡像既有 read 工具，回傳序列化字串；測試直呼 resource 函式。
"""
import json
from pathlib import Path

import pytest

# fixtures 在 repo 根 tests/fixtures/（opensesame-mcp/tests → opensesame-mcp → repo 根）
FIXTURE = str(
    Path(__file__).parent.parent.parent / "tests" / "fixtures" / "visual_search_demo.osexp"
)


@pytest.fixture(scope="module")
def handle():
    from jatos_mcp.server import open_experiment, close_experiment
    h = open_experiment(FIXTURE)
    yield h
    close_experiment(h)


# ── osexp://{handle}/metadata ────────────────────────────────


# ── osexp://{handle}/items ───────────────────────────────────


# ── osexp://{handle}/item/{name} ─────────────────────────────


# ── osexp://{handle}/inline/{name}/{phase} → text/plain ──────


# ── jatos://studies（憑證自環境變數；缺則回傳 error JSON，不 raise）──

def test_jatos_studies_resource_requires_creds(monkeypatch):
    from jatos_mcp.server import get_jatos_studies_resource
    monkeypatch.delenv("JATOS_URL", raising=False)
    monkeypatch.delenv("JATOS_TOKEN", raising=False)
    result = get_jatos_studies_resource()
    data = json.loads(result)
    assert "error" in data
