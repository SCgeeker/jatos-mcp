# jatos-mcp -- script-type agnostic MCP/CLI toolset for JATOS.
# Copyright 2026 Sau-Chin Chen
# Licensed under the Apache License, Version 2.0; see the LICENSE file in this directory.
"""Unpack a JATOS results archive as it is, for any script type (tasks section 7).

``export_jatos_results`` flattens result data into one CSV and assumes each row is a JSON
object, which fits OSWeb.  A study written with another library may send CSV, one JSON
document, plain text, or upload files (audio, video, images).  This module makes no assumption
about the data: every component result's ``data.txt`` and uploaded files are written out
unchanged, and an index says which study result, worker, state and **component** each belongs
to -- a multi-component study cannot be read without the last.

Pure functions; the download lives in server.py (``export_jatos_result_files``).
"""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from pathlib import Path, PurePosixPath

_ENTRY_RE = re.compile(r"^study_result_(\d+)/comp[-_]result_(\d+)/(.+)$")

INDEX_COLUMNS = ("study_result_id", "worker_id", "worker_type", "study_state", "batch_id",
                 "group_id", "component_result_id", "component_id", "component_uuid",
                 "component_title", "component_state", "data_file", "data_bytes", "files")


class ArchiveRefused(Exception):
    """The archive cannot be unpacked safely or is not a results archive."""


def _metadata(zf: zipfile.ZipFile) -> tuple[dict, dict]:
    """(study result id -> its metadata, component result id -> its metadata); empty when absent."""
    study_meta: dict = {}
    comp_meta: dict = {}
    try:
        meta = json.loads(zf.read("metadata.json").decode("utf-8", "replace"))
    except (KeyError, ValueError):
        return study_meta, comp_meta
    studies = meta.get("data", []) if isinstance(meta, dict) else (meta or [])
    for s in studies if isinstance(studies, list) else []:
        for sr in (s.get("studyResults") or []) if isinstance(s, dict) else []:
            try:
                study_meta[int(sr.get("id"))] = sr
            except (TypeError, ValueError):
                continue
            for cr in sr.get("componentResults") or []:
                try:
                    comp_meta[int(cr.get("id"))] = cr
                except (TypeError, ValueError):
                    continue
    return study_meta, comp_meta


def unpack_results_archive(zip_bytes: bytes, out_dir: str | Path, *, state_filter: str = "",
                           component_titles: dict | None = None) -> dict:
    """Write every component result's data and uploaded files under ``out_dir`` and index them.

    Layout: ``out_dir/study_result_<id>/comp-result_<id>/data.txt`` and ``.../files/<name>``,
    as in the archive, plus ``metadata.json`` (the archive's own, unchanged), ``index.json``
    and ``index.csv``.  ``state_filter`` keeps only study results in that state.
    ``component_titles`` maps component id -> title for the index.  Nothing is parsed or
    converted.  An entry that would land outside ``out_dir`` refuses the whole archive.
    """
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise ArchiveRefused(f"not a ZIP archive: {exc}") from None
    out = Path(out_dir).resolve()
    names = [n for n in zf.namelist() if not n.endswith("/")]
    for n in names:
        parts = PurePosixPath(n.replace("\\", "/")).parts
        if n.startswith(("/", "\\")) or ".." in parts or (parts and ":" in parts[0]):
            raise ArchiveRefused(f"archive entry {n!r} would be written outside the output directory")
    study_meta, comp_meta = _metadata(zf)
    titles = {str(k): v for k, v in (component_titles or {}).items()}

    rows: dict = {}
    skipped_states: dict = {}
    other = []
    out.mkdir(parents=True, exist_ok=True)
    for n in sorted(names):
        norm = n.replace("\\", "/")
        m = _ENTRY_RE.match(norm)
        if not m:
            if norm != "metadata.json":
                other.append(norm)
            continue
        srid, crid, rest = int(m.group(1)), int(m.group(2)), m.group(3)
        sr = study_meta.get(srid, {})
        state = sr.get("studyState")
        if state_filter and state != state_filter:
            skipped_states[srid] = state
            continue
        cr = comp_meta.get(crid, {})
        key = (srid, crid)
        if key not in rows:
            cid = cr.get("componentId")
            rows[key] = {
                "study_result_id": srid, "worker_id": sr.get("workerId"),
                "worker_type": sr.get("workerType"), "study_state": state,
                "batch_id": sr.get("batchId"), "group_id": sr.get("groupId"),
                "component_result_id": crid, "component_id": cid,
                "component_uuid": cr.get("componentUuid"),
                "component_title": titles.get(str(cid)),
                "component_state": cr.get("componentState"),
                "data_file": None, "data_bytes": 0, "files": [],
            }
        target = out / norm
        target.parent.mkdir(parents=True, exist_ok=True)
        data = zf.read(n)
        target.write_bytes(data)
        if rest == "data.txt":
            rows[key]["data_file"] = norm
            rows[key]["data_bytes"] = len(data)
        else:
            rows[key]["files"].append({"path": norm, "bytes": len(data)})

    if "metadata.json" in [x.replace("\\", "/") for x in names]:
        (out / "metadata.json").write_bytes(zf.read("metadata.json"))
    index = [rows[k] for k in sorted(rows)]
    # component results the metadata lists but the archive holds nothing for (no data, no files)
    listed = {(srid, int(cr.get("id"))) for srid, sr in study_meta.items()
              if not (state_filter and sr.get("studyState") != state_filter)
              for cr in (sr.get("componentResults") or []) if cr.get("id") is not None}
    without_content = sorted(listed - set(rows))
    (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", "utf-8")
    with open(out / "index.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=INDEX_COLUMNS, quoting=csv.QUOTE_ALL)
        w.writeheader()
        for row in index:
            w.writerow({**row, "files": ";".join(x["path"] for x in row["files"])})
    return {
        "out_dir": str(out),
        "index_json": str(out / "index.json"),
        "index_csv": str(out / "index.csv"),
        "study_result_count": len({k[0] for k in rows}),
        "component_result_count": len(rows),
        "data_file_count": sum(1 for r in index if r["data_file"]),
        "uploaded_file_count": sum(len(r["files"]) for r in index),
        "bytes_written": sum(r["data_bytes"] + sum(x["bytes"] for x in r["files"]) for r in index),
        "components": sorted({str(r["component_id"]) for r in index if r["component_id"] is not None}),
        "component_results_without_content": [{"study_result_id": a, "component_result_id": b}
                                              for a, b in without_content],
        "skipped_by_state": len(skipped_states),
        "unrecognised_entries": other,
    }
