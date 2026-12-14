"""Agent 邊界防護：jatos_import_study 的部署能力閘、覆蓋閘、稽核 log，
以及 jatos://studies resource 的 never-throw 保證。

對應 openspec/changes/enforce-agent-boundaries/。
沿用 test_jatos_import.py 的 _FakeResp + monkeypatch httpx mock 手法。
"""
import json

import httpx
import pytest
from jatos_mcp import server as srv

STUDY_UUID = "12345678-1234-1234-1234-123456789abc"  # 見 conftest.MINIMAL_SCRIPT


class _FakeResp:
    def __init__(self, body, status=200):
        self._body = body
        self.status_code = status

    def raise_for_status(self):
        pass

    def json(self):
        return self._body


def _fail_if_called(name):
    """回傳一個 fake：只要被呼叫就讓測試失敗（用於斷言「零網路呼叫」）。"""

    def _fake(*a, **k):
        pytest.fail(f"httpx.{name} 不應被呼叫")

    return _fake


def _no_existing_study_get(url, **k):
    return _FakeResp({"data": []}, 200)


def _existing_study_get(url, **k):
    return _FakeResp(
        {"data": [{"id": 9, "uuid": STUDY_UUID, "title": "Existing Study"}]}, 200
    )


def _existing_study_get_with_detail(url, **k):
    """pre-flight 清單之外，另回應覆蓋前讀取的 study 設定（fix-jatos-inplace-update）。"""
    if url.endswith("/jatos/api/v1/studies/9/properties"):
        return _FakeResp({"data": {"id": 9, "uuid": STUDY_UUID, "title": "Existing Study",
                      "endRedirectUrl": None, "studyEntryMsg": None, "studyInput": None,
                      "comments": "OSWeb JZIP Format v1", "linearStudy": False,
                      "allowPreview": False, "groupStudy": False,
                      "components": [{"id": 50, "uuid": "9bf8f609-c876-486f-9b41-e2fbf67d6d80",
                                      "active": True, "comments": None, "reloadable": False}]}}, 200)
    return _existing_study_get(url, **k)


def _fresh_post(url, **k):
    return _FakeResp({"id": 7, "uuid": STUDY_UUID, "studyExists": False}, 201)


# ── 閘 1：部署能力（JATOS_ALLOW_DEPLOY）───────────────────────────


# ── 閘 2：覆蓋（overwrite_study_id）───────────────────────────────


# ── 稽核 log ───────────────────────────────────────────────────


# ── jatos://studies resource：never-throw ─────────────────────────

def test_jatos_resource_missing_env_returns_error_json(monkeypatch):
    monkeypatch.delenv("JATOS_URL", raising=False)
    monkeypatch.delenv("JATOS_TOKEN", raising=False)

    result = srv.get_jatos_studies_resource()

    assert isinstance(result, str)
    assert "error" in result
