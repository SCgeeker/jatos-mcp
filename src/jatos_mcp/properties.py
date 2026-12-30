# jatos-mcp -- script-type agnostic MCP/CLI toolset for JATOS.
# Copyright 2026 Sau-Chin Chen
# Licensed under the Apache License, Version 2.0; see the LICENSE file in this directory.
"""Normalise JATOS's study-properties response (openspec: add-jatos-properties-read).

Pure functions: no network, no file access.  Field names follow ``jatos-api.yaml`` 1.1.0
(schemas ``Study``, ``Component``, ``Batch``).  The response carries arrays named ``components``
and ``batches`` (not the Java field names ``componentList`` / ``batchList``); both spellings are
accepted in case another server version differs.  Study members are reduced to a count: their
user names are often e-mail addresses (csc's ruling, 2026-12-15).
"""

from __future__ import annotations

import json

STUDY_FIELDS = ("title", "description", "locked", "active", "groupStudy", "linearStudy",
                "allowPreview", "dirName", "comments", "endRedirectUrl", "studyEntryMsg",
                "groupSessionWriteScope")
COMPONENT_FIELDS = ("title", "htmlFilePath", "active", "reloadable", "comments")
BATCH_FIELDS = ("title", "active", "maxActiveMembers", "maxTotalMembers", "maxTotalWorkers",
                "allowedWorkerTypes", "comments")


def parse_input(raw) -> dict:
    """An input as stored plus, when it is JSON, the parsed value.

    JATOS stores inputs as JSON text; a server may also hand back an object.  A value that does not
    parse is reported in ``error`` instead of failing the whole call.
    """
    if raw is None or raw == "":
        return {"raw": raw, "value": None}
    if isinstance(raw, (dict, list)):
        return {"raw": json.dumps(raw, ensure_ascii=False), "value": raw}
    if isinstance(raw, str):
        try:
            return {"raw": raw, "value": json.loads(raw)}
        except ValueError as e:
            return {"raw": raw, "value": None, "error": f"not valid JSON: {e}"}
    return {"raw": raw, "value": raw}


def _list(data: dict, *names) -> list:
    for n in names:
        v = data.get(n)
        if isinstance(v, list):
            return v
    return []


def normalize_batch(b: dict, index: int) -> dict:
    out = {"batch_id": b.get("id"), "uuid": b.get("uuid"), "is_default": index == 0}
    for f in BATCH_FIELDS:
        out[f] = b.get(f)
    out["batch_input"] = parse_input(b.get("batchInput"))
    return out


def normalize_component(c: dict, index: int) -> dict:
    out = {"component_id": c.get("id"), "uuid": c.get("uuid"), "position": index + 1}
    for f in COMPONENT_FIELDS:
        out[f] = c.get(f)
    out["component_input"] = parse_input(c.get("componentInput"))
    return out


def missing_fields(data: dict) -> list[str]:
    """Properties the server did not send; one sent as null is not missing (openspec: read-one-study-only)."""
    out = [f"study.{f}" for f in STUDY_FIELDS if f not in data]
    if "studyInput" not in data and "jsonData" not in data:
        out.append("study.studyInput")
    for name, alias, fields in (("components", "componentList", (*COMPONENT_FIELDS, "componentInput")),
                                ("batches", "batchList", (*BATCH_FIELDS, "batchInput"))):
        for i, item in enumerate(_list(data, name, alias)):
            if isinstance(item, dict):
                out += [f"{name}[{i}].{f}" for f in fields if f not in item]
    return out


def normalize_study_properties(data) -> dict:
    """``data`` of ``GET /studies/{id}/properties`` → study, components, batches, member_count,
    missing_fields."""
    if not isinstance(data, dict):
        raise ValueError("the server's study properties are not a JSON object")
    if not any(isinstance(data.get(n), list) for n in ("batches", "batchList")):
        # every study has a batch: without the list this is not the answer that was asked for
        raise ValueError("the server's study properties have no batches list")
    study = {"study_id": data.get("id"), "uuid": data.get("uuid")}
    for f in STUDY_FIELDS:
        study[f] = data.get(f)
    raw_input = data.get("studyInput")
    if raw_input is None and "jsonData" in data:  # older servers and exports use the alias
        raw_input = data.get("jsonData")
    study["study_input"] = parse_input(raw_input)
    members = data.get("members")
    return {
        "study": study,
        "components": [normalize_component(c, i) for i, c in
                       enumerate(_list(data, "components", "componentList")) if isinstance(c, dict)],
        "batches": [normalize_batch(b, i) for i, b in
                    enumerate(_list(data, "batches", "batchList")) if isinstance(b, dict)],
        "member_count": len(members) if isinstance(members, list) else None,
        "missing_fields": missing_fields(data),
    }
