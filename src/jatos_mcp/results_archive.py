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
import os
import re
import zipfile
from pathlib import Path, PurePosixPath

_ENTRY_RE = re.compile(r"^study_result_(\d+)/comp[-_]result_(\d+)/(.+)$")

# written by the file manager when someone opens the folder
_FILE_MANAGER_FILES = {".DS_Store", "Thumbs.db", "desktop.ini"}

INDEX_COLUMNS = ("study_result_id", "worker_id", "worker_type", "study_state", "batch_id",
                 "group_id", "component_result_id", "component_id", "component_uuid",
                 "component_title", "component_state", "data_file", "data_bytes", "files")


class ArchiveRefused(Exception):
    """The archive cannot be unpacked safely or is not a results archive."""


def read_result_metadata(zf: zipfile.ZipFile) -> dict | None:
    """Study result id -> its metadata, or None when ``metadata.json`` cannot be relied on.

    None means missing, unparsable, or not of the expected structure.  An empty dict means the
    file is fine and the server has no result: callers must not confuse the two.
    """
    try:
        meta = json.loads(zf.read("metadata.json").decode("utf-8"))
        studies = meta["data"] if isinstance(meta, dict) else meta
        if not isinstance(studies, list):
            return None
        found: dict = {}
        for study in studies:
            if not isinstance(study["studyResults"], list):
                return None
            for sr in study["studyResults"]:
                comps = sr.get("componentResults")
                if comps is not None:
                    if not isinstance(comps, list):
                        return None
                    for cr in comps:
                        int(cr["id"])
                found[int(sr["id"])] = sr
        return found
    except (KeyError, ValueError, TypeError, AttributeError):
        return None


def refuse_unusable_metadata(study_meta: dict | None, has_data: bool, filters: str) -> None:
    """Raise ArchiveRefused when, without metadata, the answer would be wrong but look right."""
    if study_meta is not None:
        return
    if filters:
        raise ArchiveRefused(f"metadata.json is missing or damaged, so {filters} cannot be applied; "
                             "nothing was written. Export without that filter to get the data")
    if not has_data:
        raise ArchiveRefused("metadata.json is missing or damaged and there is no data either, so "
                             "whether the study has results is unknown; nothing was written")


def refuse_stale_results(out: Path, to_write: list[str]) -> None:
    """Raise ArchiveRefused when ``out`` holds result files this export would not write.

    They would stay beside the new index and look like part of it.  They are not deleted: only the
    user knows whether they are still needed.  Files that are not laid out as results are ignored.
    """
    keep = {os.path.normcase(n) for n in to_write}
    stale = [rel for d in sorted(out.glob("study_result_*")) for p in sorted(d.rglob("*")) if p.is_file()
             if p.name not in _FILE_MANAGER_FILES
             and _ENTRY_RE.match(rel := p.relative_to(out).as_posix()) and os.path.normcase(rel) not in keep]
    if stale:
        more = f" and {len(stale) - 3} more" if len(stale) > 3 else ""
        raise ArchiveRefused(f"{out} already holds result files that are not part of this export "
                             f"({', '.join(stale[:3])}{more}); nothing was written. Use a new out_dir")


def unpack_results_archive(zip_bytes: bytes, out_dir: str | Path, *, state_filter: str = "",
                           component_titles: dict | None = None) -> dict:
    """Write every component result's data and uploaded files under ``out_dir`` and index them.

    Layout: ``out_dir/study_result_<id>/comp-result_<id>/data.txt`` and ``.../files/<name>``,
    as in the archive, plus ``metadata.json`` (the archive's own, unchanged), ``index.json``
    and ``index.csv``.  ``state_filter`` keeps only study results in that state.
    ``component_titles`` maps component id -> title for the index.  Nothing is parsed or
    converted.  A component result the archive holds nothing for still gets an index row.
    An entry that would land outside ``out_dir``, or a ``state_filter`` that cannot be applied
    because the metadata is unusable, refuses the whole archive.  So does an ``out_dir`` holding
    result files of an earlier export that this one would not overwrite.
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
    read_meta = read_result_metadata(zf)
    refuse_unusable_metadata(read_meta, any(_ENTRY_RE.match(n.replace("\\", "/")) for n in names),
                             "the state filter" if state_filter else "")
    study_meta = read_meta or {}
    in_scope = {srid for srid, sr in study_meta.items()
                if not state_filter or sr.get("studyState") == state_filter}
    titles = {str(k): v for k, v in (component_titles or {}).items()}
    refuse_stale_results(out, [norm for norm in (n.replace("\\", "/") for n in names)
                               if (m := _ENTRY_RE.match(norm))
                               and (not state_filter or int(m.group(1)) in in_scope)])

    def new_row(srid: int, crid: int, sr: dict, cr: dict) -> dict:
        cid = cr.get("componentId")
        return {
            "study_result_id": srid, "worker_id": sr.get("workerId"),
            "worker_type": sr.get("workerType"), "study_state": sr.get("studyState"),
            "batch_id": sr.get("batchId"), "group_id": sr.get("groupId"),
            "component_result_id": crid, "component_id": cid,
            "component_uuid": cr.get("componentUuid"),
            "component_title": titles.get(str(cid)),
            "component_state": cr.get("componentState"),
            "data_file": None, "data_bytes": 0, "files": [],
        }

    # every component result the metadata lists gets a row, whether or not it left anything
    rows: dict = {(srid, int(cr["id"])): new_row(srid, int(cr["id"]), study_meta[srid], cr)
                  for srid in in_scope for cr in study_meta[srid].get("componentResults") or []}
    with_content: set = set()
    unlisted: set = set()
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
        sr = study_meta.get(srid)
        key = (srid, crid)
        if read_meta is not None and (sr is None or (
                sr.get("componentResults") is not None
                and crid not in {int(c["id"]) for c in sr["componentResults"]})):
            unlisted.add(srid)
        if state_filter and srid not in in_scope:
            continue
        with_content.add(key)
        if key not in rows:
            rows[key] = new_row(srid, crid, sr or {}, {})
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
    without_content = sorted(set(rows) - with_content)
    results = in_scope | {k[0] for k in rows}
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
        "study_result_count": len(results),
        "component_result_count": len(rows),
        "data_file_count": sum(1 for r in index if r["data_file"]),
        "uploaded_file_count": sum(len(r["files"]) for r in index),
        "bytes_written": sum(r["data_bytes"] + sum(x["bytes"] for x in r["files"]) for r in index),
        "components": sorted({str(r["component_id"]) for r in index if r["component_id"] is not None}),
        "component_results_without_content": [{"study_result_id": a, "component_result_id": b}
                                              for a, b in without_content],
        "study_results_without_content": sorted(results - {k[0] for k in with_content}),
        "metadata_unavailable": read_meta is None,
        "results_not_in_metadata": sorted(unlisted),
        "skipped_by_state": len(set(study_meta) - in_scope),
        "unrecognised_entries": other,
    }
