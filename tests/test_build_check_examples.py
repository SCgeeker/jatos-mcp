"""Acceptance on official JATOS example studies (tasks 4.3, 4.4, 5.2, 5.3).

For each example: check -> zero errors; build twice -> same SHA-256; unpack -> every asset
byte-identical and the JAS equal except for the build identifier; rebuild the unpacked
archive -> same build identifier.

The examples recorded in tests/fixtures/examples/ always run.  Set JATOS_EXAMPLES_DIR to a
directory of downloaded .jzip files to cover every official example.
"""
import json
import os
import zipfile
from pathlib import Path

import pytest

from jatos_mcp.build import build_jatos_study
from jatos_mcp.check import check_jatos_study
from jatos_mcp.study_source import BUILD_ID_KEY

HERE = Path(__file__).parent
FORK_ROOT = HERE.parents[1]  # jatos-mcp/ lives inside the JATOS fork


def _archives():
    found = sorted((HERE / "fixtures" / "examples").glob("*.jzip"))
    potato = FORK_ROOT / "test" / "resources" / "potato_compass.jzip"
    if potato.is_file():
        found.append(potato)
    extra = os.environ.get("JATOS_EXAMPLES_DIR")
    if extra:
        found += sorted(Path(extra).glob("*.jzip"))
    return found


ARCHIVES = _archives()

#: Warnings each recorded example is known to raise beyond BUILD_ID_NOT_READ (which every
#: official example raises: none of them reads jatos_mcp_build_id).  Task 5.3 evidence.
EXPECTED_EXTRA_WARNINGS = {
    "hello_world": set(),
    "jspsych_7_simple_reaction_time_task": set(),
    "survey.js_ui_example": set(),
    "2048": set(),
    "drawing_and_upload": set(),
    "group_chat": set(),
    "potato_compass": set(),
}


def _unpack(jzip: Path, dest: Path) -> Path:
    with zipfile.ZipFile(jzip) as zf:
        zf.extractall(dest)
    return dest


def _strip_build_id(jas: dict) -> dict:
    """Study input parsed, build identifier removed, empty aliases dropped."""
    data = jas["data"]
    for key in ("studyInput", "jsonData"):
        value = json.loads(data[key]) if data.get(key) else None
        if isinstance(value, dict):
            value.pop(BUILD_ID_KEY, None)
        if value in (None, {}):
            data.pop(key, None)
        else:
            data[key] = value
    return jas


def _files(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in root.rglob("*") if p.is_file() and not p.name.endswith("jas")}


def test_recorded_examples_present():
    names = {p.stem for p in ARCHIVES}
    assert set(EXPECTED_EXTRA_WARNINGS) <= names


@pytest.mark.parametrize("jzip", ARCHIVES, ids=lambda p: p.stem)
def test_example_checks_clean_and_round_trips(jzip, tmp_path):
    src = _unpack(jzip, tmp_path / "src")

    report = check_jatos_study(str(src))
    assert report["errors"] == [], report["errors"]
    warn_codes = {w["code"] for w in report["warnings"]}
    if jzip.stem in EXPECTED_EXTRA_WARNINGS:
        assert warn_codes - {"BUILD_ID_NOT_READ"} == EXPECTED_EXTRA_WARNINGS[jzip.stem]

    a = build_jatos_study(str(src), str(tmp_path / "a.jzip"))
    b = build_jatos_study(str(src), str(tmp_path / "b.jzip"))
    assert a["ok"] and b["ok"], (a, b)
    assert a["sha256"] == b["sha256"]

    out = _unpack(Path(a["jzip_path"]), tmp_path / "out")
    assert _files(out) == _files(src)
    jas_src = json.loads(next(src.glob("*jas")).read_text("utf-8"))
    jas_out = json.loads(next(out.glob("*jas")).read_text("utf-8"))
    si_key = "studyInput" if "studyInput" in jas_out["data"] else "jsonData"
    assert json.loads(jas_out["data"][si_key])[BUILD_ID_KEY] == a["build_id"]
    assert _strip_build_id(jas_out) == _strip_build_id(jas_src)

    again = build_jatos_study(str(out), str(tmp_path / "c.jzip"))
    assert again["build_id"] == a["build_id"] and again["sha256"] == a["sha256"]
