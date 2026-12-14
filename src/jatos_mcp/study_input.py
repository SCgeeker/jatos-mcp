# jatos-mcp -- script-type agnostic MCP/CLI toolset for JATOS.
# Copyright 2026 Sau-Chin Chen
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Study input ownership (design D5): compare the server's study input with the source's.

An overwrite import replaces the study input wholesale with the .jas value (JATOS
``StudyService.updateStudyCommon``; confirmed on a local JATOS 3.11.2, 2026-12-14).  Researchers
are encouraged to edit the study input in the JATOS GUI, and it is not among the online settings
the import preserves, so an edit made online would be silently overwritten.  The source owns the
study input; before an import, a difference is reported and can be written back into the source.

Pure functions: the network call lives in server.py (``check_jatos_study_input``).
"""

from __future__ import annotations

import json
from pathlib import Path

try:
    from .study_source import BUILD_ID_KEY, STUDY_INPUT_KEYS, load_source
except ImportError:  # started as a script: no parent package (BUG-019)
    from study_source import BUILD_ID_KEY, STUDY_INPUT_KEYS, load_source  # type: ignore[no-redef]


def _normalise(value):
    """JSON value with the reserved build id removed; null, "" and {} all mean "empty"
    (JATOS gives the script ``{}`` for a blank study input)."""
    if isinstance(value, str):
        value = json.loads(value) if value.strip() else None
    if isinstance(value, dict):
        value = {k: v for k, v in value.items() if k != BUILD_ID_KEY}
        if not value:
            value = None
    return value


def source_study_input(source_dir: str | Path):
    """(normalised value, alias key, StudySource) of a source; raises ValueError when unreadable."""
    src = load_source(source_dir)
    if src.jas is None or not isinstance(src.jas.get("data"), dict):
        raise ValueError("; ".join(f.message for f in src.errors) or "no readable .jas")
    data = src.data
    key = next((k for k in STUDY_INPUT_KEYS if k in data), "studyInput")
    present = [k for k in STUDY_INPUT_KEYS if data.get(k) not in (None, "")]
    if len(present) > 1:
        raise ValueError(f"The source has both {present[0]!r} and {present[1]!r}; keep only one.")
    if present:
        key = present[0]
    try:
        value = _normalise(data.get(key))
    except json.JSONDecodeError as exc:
        raise ValueError(f"The source's {key} is not valid JSON: {exc}") from None
    return value, key, src


def diff_study_input(source_value, server_value) -> dict:
    """Compare two normalised study inputs.  Top-level keys are listed when both are objects."""
    server_value = _normalise(server_value)
    same = source_value == server_value
    out = {"same": same, "source": source_value, "server": server_value}
    if not same and isinstance(source_value, (dict, type(None))) and isinstance(server_value, (dict, type(None))):
        a, b = source_value or {}, server_value or {}
        out["only_in_source"] = sorted(set(a) - set(b))
        out["only_on_server"] = sorted(set(b) - set(a))
        out["changed"] = sorted(k for k in set(a) & set(b) if a[k] != b[k])
    return out


def write_back(src, key: str, server_value) -> None:
    """Write the server's study input into the source .jas (build id excluded; the source
    never stores one, packaging adds it)."""
    value = _normalise(server_value)
    jas = src.jas
    jas["data"][key] = None if value is None else json.dumps(value, ensure_ascii=False,
                                                              separators=(",", ":"))
    for other in STUDY_INPUT_KEYS:
        if other != key and jas["data"].get(other) in (None, ""):
            jas["data"].pop(other, None)
    src.jas_path.write_text(json.dumps(jas, ensure_ascii=False, indent=2) + "\n", "utf-8")
