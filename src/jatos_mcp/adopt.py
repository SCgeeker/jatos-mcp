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

"""Adopt a native export into a persistent study source directory (design D1, "adopt").

Native tools do not keep a study's identity across exports:

- lab.js builder and jsPsych Builder write a fresh study uuid and fresh component uuids on
  every export (jsPsych Builder also puts a version into dirName and title);
- OpenSesame/OSWeb keeps the study uuid but writes no component uuid;
- PsychoPy, SurveyJS, PsyToolkit and hand-written studies have no ``.jas`` at all;
- every native exporter writes ``studyInput`` (``jsonData``) as null.

Importing such an export directly makes a new study, or a new component on every update, and
clears the study input.  So the study source directory is the long-lived copy that owns the
identity and the study input; a native export is material merged into it:

======================  ==============================================================
From the export         assets (the whole assets directory is replaced), and per component
                        ``htmlFilePath``, ``title`` and ``componentInput`` (exporters write
                        their run parameters there, e.g. OSWeb)
From the source         study ``uuid``, ``title``, ``dirName``, ``description``,
                        ``studyInput``, ``batchList`` and every other study property;
                        per component ``uuid``, ``active``, ``reloadable``, ``comments``
======================  ==============================================================

Components are paired by position.  If the counts differ, adoption is refused unless the
caller gives ``component_map``: for each component of the export, the index of the source
component whose identity it inherits, or ``None`` for a new component (a new uuid is written
into the source and fixed from then on).

When the source directory has no ``.jas`` yet, adoption creates it once: from the export's
``.jas`` when there is one (missing uuids are filled in), otherwise from the export folder and
``components`` (or its only HTML file).  Identity created here is written to the source and
never regenerated.

The source is changed only if the merged result passes ``check_jatos_study`` without errors.
The previous assets directory is kept next to the source as ``<source>.adopt-backup/``.
"""

from __future__ import annotations

import copy
import json
import re
import shutil
import tempfile
import uuid as _uuid
import zipfile
from pathlib import Path

try:
    from .check import check_source
    from .identity import NEW_IDENTITY_NOTE, renew_jas_identity
    from .study_source import COMPONENT_INPUT_KEYS, StudySource, load_source
except ImportError:  # started as a script: no parent package (BUG-019)
    from check import check_source  # type: ignore[no-redef]
    from identity import NEW_IDENTITY_NOTE, renew_jas_identity  # type: ignore[no-redef]
    from study_source import COMPONENT_INPUT_KEYS, StudySource, load_source  # type: ignore[no-redef]


class AdoptRefused(Exception):
    """Content problem that stops adoption; the message is for the user."""


#: Per-component fields that belong to the source (identity and settings people set in JATOS).
SOURCE_COMPONENT_FIELDS = ("uuid", "active", "reloadable", "comments")


def _new_uuid() -> str:
    return str(_uuid.uuid4())


def _unpack_export(export_path: Path, work: Path, name: str = "export",
                   notes: list | None = None) -> Path:
    """A .jzip / .zip is unpacked into ``work``; a directory is used as is.

    Entry names that start with "/" are taken as relative (some archives, four official JATOS
    examples among them, are written that way and JATOS itself rejects them with 400).  An
    entry that would still land outside the archive ("..", a drive letter) is refused.
    """
    if export_path.is_dir():
        return export_path
    if not export_path.is_file():
        raise AdoptRefused(f"{name.capitalize()} not found: {export_path}")
    if not zipfile.is_zipfile(export_path):
        raise AdoptRefused(f"{export_path.name} is neither a directory nor a zip archive (.jzip).")
    dest = work / name
    dest.mkdir()
    base = dest.resolve()
    stripped = 0
    with zipfile.ZipFile(export_path) as zf:
        for info in zf.infolist():
            rel = info.filename.replace("\\", "/")
            clean = rel.lstrip("/")
            if clean != rel:
                stripped += 1
            parts = [p for p in clean.split("/") if p not in ("", ".")]
            target = dest.joinpath(*parts).resolve() if parts else base
            try:
                target.relative_to(base)
            except ValueError:
                target = None
            if target is None or ".." in parts or any(":" in p for p in parts[:1]):
                raise AdoptRefused(f"{export_path.name} contains an entry outside the archive: "
                                   f"{info.filename!r}")
            if not parts:
                continue
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as fsrc, open(target, "wb") as fdst:
                shutil.copyfileobj(fsrc, fdst)
    if stripped and notes is not None:
        notes.append(f"{export_path.name}: {stripped} entry name(s) started with '/' and were taken as "
                     "relative paths. JATOS rejects such an archive (HTTP 400); the adopted source "
                     "and the packages built from it are clean.")
    return dest


#: Directory names so common that two studies on one server easily share them.
GENERIC_DIR_NAMES = ("study", "experiment", "assets", "html", "www", "dist", "build")


def _text_inputs(jas: dict) -> list[str]:
    """Turn a study / component input stored as a JSON object or array into JSON text (lossless).

    Old study files hold the input as an object; JATOS and build_id handling expect text.
    """
    changed = []

    def fix(obj: dict, keys: tuple, label: str) -> None:
        for k in keys:
            if isinstance(obj.get(k), (dict, list)):
                obj[k] = json.dumps(obj[k], ensure_ascii=False)
                changed.append(f"{label} {k}")

    data = jas["data"]
    fix(data, ("studyInput", "jsonData"), "study")
    for c in data.get("componentList") or []:
        if isinstance(c, dict):
            fix(c, COMPONENT_INPUT_KEYS, f"component '{c.get('title')}'")
    return changed


def _export_jas_and_assets(export_dir: Path) -> tuple[dict | None, Path]:
    """(JAS dict or None, assets directory) of an unpacked export."""
    jas_files = [p for p in export_dir.iterdir() if p.is_file() and p.name.endswith("jas")]
    if len(jas_files) > 1:
        raise AdoptRefused(f"The export has more than one .jas file: {sorted(p.name for p in jas_files)}")
    if not jas_files:
        return None, export_dir  # assets-only export (PsychoPy, SurveyJS, hand-written)
    try:
        jas = json.loads(jas_files[0].read_text("utf-8"))
        data = jas["data"]
        assert isinstance(data, dict)
    except Exception:
        raise AdoptRefused(f"The export's {jas_files[0].name} is not a readable JATOS study file.") from None
    dirs = [p for p in export_dir.iterdir() if p.is_dir()]
    dir_name = data.get("dirName")
    if isinstance(dir_name, str) and (export_dir / dir_name).is_dir():
        return jas, export_dir / dir_name
    if len(dirs) == 1:
        return jas, dirs[0]
    raise AdoptRefused(f"Cannot tell which directory of the export holds the study assets: "
                       f"{sorted(p.name for p in dirs)}")


def _component_input(c: dict):
    for k in COMPONENT_INPUT_KEYS:
        if k in c:
            return k, c[k]
    return None, None


def _merge_component(src_c: dict | None, exp_c: dict) -> dict:
    """Identity and settings from the source component, content from the export component."""
    out = copy.deepcopy(src_c) if src_c is not None else {}
    if src_c is None:
        out["uuid"] = _new_uuid()
        out.setdefault("active", exp_c.get("active", True))
        out.setdefault("reloadable", exp_c.get("reloadable", False))
    out["title"] = exp_c.get("title")
    out["htmlFilePath"] = exp_c.get("htmlFilePath")
    exp_key, exp_val = _component_input(exp_c)
    for k in COMPONENT_INPUT_KEYS:
        out.pop(k, None)
    out[exp_key or "componentInput"] = exp_val
    return out


def _sanitize_dir_name(name: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("._") or "study"
    return clean[:100]


def _jas_from_assets(export_assets: Path, components: list[dict] | None, study_title: str) -> dict:
    """A first .jas for an export that has none."""
    if components:
        comps = []
        for i, c in enumerate(components):
            if not isinstance(c, dict) or not c.get("html_file_path"):
                raise AdoptRefused(f"components[{i}] needs html_file_path (and optionally title).")
            path = str(c["html_file_path"])
            comps.append({"title": c.get("title") or Path(path).stem, "htmlFilePath": path})
    else:
        htmls = sorted(p.name for p in export_assets.iterdir()
                       if p.is_file() and p.suffix.lower() in (".html", ".htm"))
        if len(htmls) != 1:
            raise AdoptRefused(
                "The export has no .jas and " + (f"{len(htmls)} top-level HTML files ({', '.join(htmls)})"
                                                 if htmls else "no top-level HTML file")
                + ", so the components are not known. Pass components=[{\"title\": ..., "
                "\"html_file_path\": ...}, ...] in run order.")
        comps = [{"title": Path(htmls[0]).stem, "htmlFilePath": htmls[0]}]
    title = study_title or export_assets.name
    return {"version": "3", "data": {
        "uuid": None,  # filled in by _fill_identity
        "title": title,
        "description": "",
        "groupStudy": False,
        "linearStudy": False,
        "dirName": _sanitize_dir_name(export_assets.name),
        "comments": None,
        "studyInput": None,
        "endRedirectUrl": None,
        "componentList": [{**c, "reloadable": False, "active": True, "comments": None,
                           "componentInput": None} for c in comps],
        "batchList": [],  # JATOS creates the default batch on import (StudyService)
    }}


def _fill_identity(jas: dict) -> list[str]:
    """Fill missing study / component uuids; return what was created."""
    created = []
    data = jas["data"]
    if not isinstance(data.get("uuid"), str) or not data["uuid"].strip():
        data["uuid"] = _new_uuid()
        created.append("study uuid")
    for c in data.get("componentList") or []:
        if isinstance(c, dict) and (not isinstance(c.get("uuid"), str) or not c["uuid"].strip()):
            c["uuid"] = _new_uuid()
            created.append(f"component uuid of '{c.get('title')}'")
    return created


def _merged_jas(src: StudySource, exp_jas: dict | None, export_assets: Path,
                component_map: list | None, components: list[dict] | None) -> tuple[dict, dict]:
    """The merged JAS for an existing source, plus a report of the pairing."""
    if exp_jas is not None:
        exp_comps = [c for c in exp_jas["data"].get("componentList") or [] if isinstance(c, dict)]
    else:
        exp_comps = _jas_from_assets(export_assets, components, "")["data"]["componentList"]
    src_comps = src.components
    active = [i for i, c in enumerate(src_comps) if c.get("active", True) is not False]
    if component_map is None and len(exp_comps) != len(src_comps) and len(exp_comps) == len(active):
        # A JATOS export keeps components that earlier imports turned inactive (JATOS never
        # deletes them).  Native exports only know the live ones, so pair with the active
        # components in order; the inactive ones are reported as dropped and stay inactive online.
        component_map = active
    if component_map is None:
        if len(exp_comps) != len(src_comps):
            raise AdoptRefused(
                f"The export has {len(exp_comps)} component(s) ({[c.get('title') for c in exp_comps]}) "
                f"but the source has {len(src_comps)} ({[c.get('title') for c in src_comps]}). "
                "Pairing by position would be a guess. Pass component_map: for each export component, "
                "the index of the source component whose identity it keeps, or null for a new one.")
        component_map = list(range(len(exp_comps)))
    if len(component_map) != len(exp_comps):
        raise AdoptRefused(f"component_map has {len(component_map)} entries; the export has "
                           f"{len(exp_comps)} components.")
    used = [i for i in component_map if i is not None]
    if any(not isinstance(i, int) or i < 0 or i >= len(src_comps) for i in used):
        raise AdoptRefused(f"component_map entries must be null or an index 0..{len(src_comps) - 1}.")
    if len(set(used)) != len(used):
        raise AdoptRefused("component_map uses a source component twice; a uuid can belong to one "
                           "component only.")

    jas = copy.deepcopy(src.jas)
    merged = [_merge_component(src_comps[i] if i is not None else None, ec)
              for ec, i in zip(exp_comps, component_map)]
    jas["data"]["componentList"] = merged
    dropped = [src_comps[i].get("title") for i in range(len(src_comps)) if i not in used]
    pairing = [{"export_title": ec.get("title"), "source_index": i,
                "uuid": m["uuid"], "new": i is None}
               for ec, i, m in zip(exp_comps, component_map, merged)]
    return jas, {"pairing": pairing, "dropped_source_components": dropped}


def _write_jas(path: Path, jas: dict) -> None:
    path.write_text(json.dumps(jas, ensure_ascii=False, indent=2) + "\n", "utf-8")


#: Said on every first adoption without a seed (local JATOS 3.11.2 test, 2026-12-14).
FIRST_ADOPT_ONLINE_NOTE = (
    "The source was created from the export alone. If this study is ALREADY on a JATOS server, its "
    "online component uuids are not in the source, so the first import would add new components and "
    "turn the online ones inactive. In that case delete this source and adopt again with seed_from = "
    "the study's JATOS export (export_jatos_study), so the source starts with the online identity.")


def _uuid_mismatch(exp_jas: dict | None, source_uuid) -> dict | None:
    """Both study uuids when the export carries another one than the source, else None."""
    exp_uuid = (exp_jas or {}).get("data", {}).get("uuid")
    pair = [str(u or "").strip() for u in (exp_uuid, source_uuid)]
    if not all(pair) or pair[0].lower() == pair[1].lower():
        return None
    return {"export": pair[0], "source": pair[1]}


def _load_seed(seed_path: Path, work: Path) -> StudySource:
    """A JATOS export of the online study, used as the starting source (identity from the server)."""
    seed_dir = _unpack_export(seed_path, work, "seed")
    seed = load_source(seed_dir)
    report = check_source(load_source(seed_dir))
    missing = [e["message"] for e in report["errors"]
               if e["code"] in ("JAS_MISSING", "JAS_MULTIPLE", "JAS_UNPARSEABLE", "JAS_NO_DATA",
                                "STUDY_UUID_MISSING", "COMPONENT_UUID_MISSING", "ASSETS_DIR_MISSING",
                                "DIRNAME_MISMATCH", "DIRNAME_MISSING")]
    if missing:
        raise AdoptRefused("seed_from must be the study's own JATOS export (one .jas with study and "
                           "component uuids, plus its assets directory): " + "; ".join(missing))
    return seed


def adopt_into_source(source_dir: str | Path, export_path: str | Path, *,
                      component_map: list | None = None, components: list[dict] | None = None,
                      study_title: str = "", seed_from: str | Path | None = None,
                      new_identity: bool = False) -> dict:
    """Merge a native export into ``source_dir`` (creating it on first use).  Raises AdoptRefused.

    ``seed_from``: on the first adoption only, the JATOS export of the study as it is online.
    The source then starts as that export (online study uuid, component uuids, study input,
    batches) and the native export is merged into it like any later adoption.

    ``new_identity``: on the first adoption only and never with ``seed_from``: the study,
    component and batch uuids of the export are replaced by new ones, for an export that is
    used as the starting point of a different study (its uuids may be in use already).
    """
    source = Path(source_dir)
    export_path = Path(export_path)
    if source.exists() and not source.is_dir():
        raise AdoptRefused(f"Source path exists and is not a directory: {source}")
    try:
        export_path.resolve().relative_to(source.resolve())
        raise AdoptRefused("The export is inside the source directory; put it somewhere else.")
    except ValueError:
        pass

    existing = load_source(source) if source.is_dir() and any(source.iterdir()) else None
    if existing is not None:
        unreadable = [f for f in existing.errors
                      if f.code in ("JAS_MULTIPLE", "JAS_UNPARSEABLE", "JAS_NO_DATA")]
        if unreadable:
            raise AdoptRefused("The source's .jas cannot be used: "
                               + "; ".join(f.message for f in unreadable))
    first_time = existing is None or existing.jas_path is None
    if first_time and existing is not None and existing.top_level_dirs:
        raise AdoptRefused(f"{source} has no .jas but already has directories "
                           f"({[p.name for p in existing.top_level_dirs]}); adopt into an empty "
                           "directory or into an existing study source.")

    with tempfile.TemporaryDirectory(prefix="jatos-mcp-adopt-") as tmp:
        work = Path(tmp)
        report: dict = {"first_time": first_time, "identity_created": [], "seeded_from": None,
                        "uuid_mismatch": None, "notes": []}
        export_dir = _unpack_export(export_path, work, notes=report["notes"])
        exp_jas, export_assets = _export_jas_and_assets(export_dir)
        base = existing
        if new_identity and seed_from:
            raise AdoptRefused("new_identity cannot be combined with seed_from: a seed exists to keep "
                               "the online identity.")
        if new_identity and not first_time:
            raise AdoptRefused("new_identity with adopt_from only applies when the source is created. "
                               "To renew an existing source's identity call build_jatos_study("
                               "new_identity=True) without adopt_from.")
        if seed_from:
            if not first_time:
                raise AdoptRefused("seed_from only applies when the source is created; this source "
                                   "already has a .jas and keeps its identity.")
            if study_title:
                raise AdoptRefused("study_title cannot be combined with seed_from: the title comes "
                                   "from the online study.")
            base = _load_seed(Path(seed_from), work)
            report["seeded_from"] = str(seed_from)
            mismatch = report["uuid_mismatch"] = _uuid_mismatch(exp_jas, base.data.get("uuid"))
            if mismatch:
                report["notes"].append(
                    f"The export's study uuid ({mismatch['export']}) differs from the online study's "
                    f"({mismatch['source']}). Expected for lab.js and jsPsych Builder (new uuid per "
                    "export); for OSWeb it means the export belongs to another study. The online uuid "
                    "is kept.")
        if first_time and not seed_from:
            if exp_jas is not None:
                jas = copy.deepcopy(exp_jas)
                if study_title:
                    jas["data"]["title"] = study_title
                if components:
                    raise AdoptRefused("components is only for an export without a .jas; this export "
                                       "has one.")
            else:
                jas = _jas_from_assets(export_assets, components, study_title)
            report["identity_created"] = _fill_identity(jas)
            if new_identity:
                report["identity_renewed"] = renew_jas_identity(jas)
                report["notes"].append(NEW_IDENTITY_NOTE)
            jas_name = "study.jas"
            report["pairing"] = [{"export_title": c.get("title"), "source_index": None,
                                  "uuid": c.get("uuid"), "new": True}
                                 for c in jas["data"]["componentList"]]
            report["dropped_source_components"] = []
            report["notes"].append(FIRST_ADOPT_ONLINE_NOTE)
        else:
            if study_title:
                raise AdoptRefused("study_title is only used when the source is created; the source's "
                                   "title is kept. Edit it in the source .jas.")
            if not seed_from:
                report["uuid_mismatch"] = _uuid_mismatch(exp_jas, base.data.get("uuid"))
            jas, pairing = _merged_jas(base, exp_jas, export_assets, component_map, components)
            report.update(pairing)
            # a source made before identity was required (e.g. an old OSWeb export) gets it now, once
            report["identity_created"] = _fill_identity(jas)
            jas_name = base.jas_path.name
        converted = _text_inputs(jas)
        if converted:
            report["inputs_converted_to_text"] = converted
            report["notes"].append("Stored as a JSON object or array and rewritten as the equivalent "
                                   "JSON text: " + ", ".join(converted) + ".")
        dir_name = jas["data"]["dirName"]
        if first_time and isinstance(dir_name, str) and dir_name.lower() in GENERIC_DIR_NAMES:
            report["notes"].append(
                f"The assets directory name {dir_name!r} is generic. If another study on the server "
                "uses it, JATOS adds a suffix on import (e.g. _2). For a recognisable name, change "
                "dirName in the .jas and rename the directory before the first import.")
        for entry, comp in zip(report["pairing"], jas["data"]["componentList"]):
            entry["uuid"] = comp["uuid"]

        # stage the merged source and check it before touching the real one
        staged = work / "staged"
        staged.mkdir()
        _write_jas(staged / jas_name, jas)
        shutil.copytree(export_assets, staged / dir_name, symlinks=True)
        check = check_source(load_source(staged))
        if not check["ok"]:
            raise AdoptRefused("The adopted study would not be deployable, so the source was left "
                               "unchanged: " + "; ".join(e["message"] for e in check["errors"]))

        # swap in: keep the previous assets as a backup next to the source
        source.mkdir(parents=True, exist_ok=True)
        backup = None
        if base is existing and not first_time:
            backup = source.parent / f"{source.name}.adopt-backup"
            if backup.exists():
                shutil.rmtree(backup)
            backup.mkdir()
            shutil.move(str(existing.jas_path), backup / existing.jas_path.name)
            if existing.assets_dir is not None:
                shutil.move(str(existing.assets_dir), backup / existing.assets_dir.name)
        shutil.move(str(staged / dir_name), source / dir_name)
        shutil.move(str(staged / jas_name), source / jas_name)

    if report["uuid_mismatch"] and not seed_from:
        # the source decides which online study is updated, so nothing later would notice a mix-up
        m = report["uuid_mismatch"]
        report["notes"].append(
            f"CHECK BEFORE DEPLOYING: the export's study uuid ({m['export']}) differs from the source's "
            f"({m['source']}). Normal for lab.js and jsPsych Builder, which write a new uuid on every "
            "export. An OSWeb export keeps its uuid, so there it probably means the export of ANOTHER "
            "experiment was adopted. The source kept its uuid and title but now holds this export's "
            f"content; importing it would put that content into study {m['source']}. If it is the wrong "
            f"export, adopt the right one. The previous source is in {backup}")

    report.update({
        "source_dir": str(source),
        "jas_file": jas_name,
        "study_uuid": jas["data"]["uuid"],
        "component_uuids": [c["uuid"] for c in jas["data"]["componentList"]],
        "backup_dir": str(backup) if backup else None,
        "warnings": check["warnings"],
    })
    return report
