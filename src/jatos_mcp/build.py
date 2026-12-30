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

"""``build_jatos_study``: study source directory -> ``.jzip`` (spec ``jatos-study``).

Generalised from opensesame-mcp's ``_make_jzip``, which built one OSWeb component from an
``OSExperiment``.  Here the input is any study source directory and packaging changes nothing
but the build identifier:

- **No identity is generated.** A source with errors (``check_jatos_study``) is refused, so a
  missing study or component uuid stops packaging (design D2).
- **Deterministic.** Entries are sorted, timestamps and permissions fixed, so the same source
  yields byte-identical archives (same SHA-256).
- **Build identifier.** ``build_id`` = first 12 hex of SHA-256 over the JAS content (with any
  previous build identifier removed) and every asset's path and bytes.  It is written into the
  study input under ``jatos_mcp_build_id`` (design D5), which the running study reads as
  ``jatos.studyInput.jatos_mcp_build_id``.  Recording it with each result is the script-type
  toolset's job.  Because an earlier identifier is removed before hashing, repacking a built
  archive gives the same identifier.

Only the ``.jas`` and the assets directory are packaged; other top-level files are ignored
(JATOS ignores them too; ``check_jatos_study`` warns).
"""

from __future__ import annotations

import copy
import hashlib
import json
import zipfile
from pathlib import Path

try:
    from .adopt import AdoptRefused, adopt_into_source
    from .check import check_source
    from .identity import IdentityRefused, renew_source_identity
    from .study_source import BUILD_ID_KEY, STUDY_INPUT_KEYS, StudySource, iter_asset_files, load_source
except ImportError:  # started as a script: no parent package (BUG-019)
    from adopt import AdoptRefused, adopt_into_source  # type: ignore[no-redef]
    from check import check_source  # type: ignore[no-redef]
    from identity import IdentityRefused, renew_source_identity  # type: ignore[no-redef]
    from study_source import (  # type: ignore[no-redef]
        BUILD_ID_KEY, STUDY_INPUT_KEYS, StudySource, iter_asset_files, load_source,
    )

#: Fixed zip timestamp (the earliest a zip can store) so archives do not depend on mtimes.
ZIP_EPOCH = (1980, 1, 1, 0, 0, 0)
FILE_MODE = 0o100644 << 16
DIR_MODE = (0o040755 << 16) | 0x10  # 0x10: MS-DOS directory flag


class BuildRefused(Exception):
    """Content problem that stops packaging; the message is for the user."""


def _study_input_key(data: dict) -> str:
    """Write the build identifier where the source keeps its study input (alias-aware)."""
    present = [k for k in STUDY_INPUT_KEYS if k in data]
    return present[0] if present else "studyInput"


def _parse_study_input(data: dict, key: str) -> dict:
    raw = data.get(key)
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return {}
    value = json.loads(raw)  # check_jatos_study has already verified it is JSON text
    if not isinstance(value, dict):
        raise BuildRefused(
            f"The study input ('{key}' in the .jas) is a JSON {type(value).__name__}, not an object, so "
            f"the build identifier cannot be added under '{BUILD_ID_KEY}'. Make it an object "
            f"(e.g. {{\"items\": <current value>}}) and update the script that reads it.")
    return value


def _canonical_jas(jas: dict) -> dict:
    """The JAS as hashed: study input parsed (so JSON spacing does not matter), any earlier
    build identifier removed, empty input aliases dropped.  Never written to the archive."""
    out = copy.deepcopy(jas)
    data = out["data"]
    key = _study_input_key(data)
    si = _parse_study_input(data, key)
    si.pop(BUILD_ID_KEY, None)
    for alias in STUDY_INPUT_KEYS:
        data.pop(alias, None)
    data["studyInput"] = si
    return out


def compute_build_id(jas: dict, assets: list[tuple[str, Path]]) -> str:
    h = hashlib.sha256()
    h.update(b"jas\0")
    h.update(json.dumps(_canonical_jas(jas), sort_keys=True, ensure_ascii=False,
                        separators=(",", ":")).encode("utf-8"))
    for rel, p in assets:
        h.update(b"\0path\0" + rel.encode("utf-8"))
        if not rel.endswith("/"):
            h.update(b"\0sha256\0" + hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()[:12]


def _jas_with_build_id(jas: dict, build_id: str) -> dict:
    out = copy.deepcopy(jas)
    data = out["data"]
    key = _study_input_key(data)
    si = _parse_study_input(data, key)
    si[BUILD_ID_KEY] = build_id  # replaces an earlier one in place, keeps key order otherwise
    data[key] = json.dumps(si, ensure_ascii=False, separators=(",", ":"))
    # Jackson maps both aliases onto one setter in document order: an empty alias left after
    # the written key would overwrite the identifier with null.  check allows such an empty
    # duplicate, so drop it here.
    for other in STUDY_INPUT_KEYS:
        if other != key:
            data.pop(other, None)
    return out


def _zinfo(name: str, is_dir: bool) -> zipfile.ZipInfo:
    zi = zipfile.ZipInfo(name, date_time=ZIP_EPOCH)
    zi.create_system = 3  # unix, so external_attr is read as a mode
    zi.external_attr = DIR_MODE if is_dir else FILE_MODE
    zi.compress_type = zipfile.ZIP_STORED if is_dir else zipfile.ZIP_DEFLATED
    return zi


def _default_out_path(src: StudySource) -> Path:
    return src.root.resolve().parent / f"{src.root.resolve().name}.jzip"


def _apply_overrides(jas_out: dict, overrides: dict | None) -> None:
    """Write deploy-time values into the packaged JAS (never into the source).

    ``overrides`` = {"study": {field: value}, "components": {component uuid: {field: value}}}.
    Used by ``import_jatos_study`` to carry settings maintained on the server (end redirect URL,
    entry message, comments, ...) through an in-place update.  Applied after the build
    identifier is computed, so the identifier depends on the source alone and not on the
    server the package happens to be sent to.
    """
    if not overrides:
        return
    data = jas_out["data"]
    for key, value in (overrides.get("study") or {}).items():
        if key in STUDY_INPUT_KEYS:
            raise BuildRefused("The study input belongs to the source; it cannot be overridden at "
                               "packaging.")
        data[key] = value
    by_uuid = overrides.get("components") or {}
    for comp in data.get("componentList") or []:
        for key, value in (by_uuid.get(comp.get("uuid")) or {}).items():
            comp[key] = value


def build_source(src: StudySource, out_path: str | Path | None = None,
                 jas_overrides: dict | None = None) -> dict:
    report = check_source(src)
    if not report["ok"]:
        raise BuildRefused("The study source has errors; fix them first (packaging never repairs or "
                           "invents anything): " + "; ".join(e["message"] for e in report["errors"]))

    assets = iter_asset_files(src.assets_dir)
    build_id = compute_build_id(src.jas, assets)
    jas_out = _jas_with_build_id(src.jas, build_id)
    _apply_overrides(jas_out, jas_overrides)

    out = Path(out_path) if out_path else _default_out_path(src)
    if out.suffix.lower() != ".jzip":
        raise BuildRefused(f"out_path must end in .jzip, got '{out.name}'.")
    out_res = out.resolve()
    try:
        out_res.relative_to(src.assets_dir.resolve())
        raise BuildRefused("out_path is inside the study assets directory; the archive would package "
                           "itself on the next build. Choose a path outside it.")
    except ValueError:
        pass
    out.parent.mkdir(parents=True, exist_ok=True)

    dir_name = src.data["dirName"]  # JATOS's name for it, even if the folder is named otherwise
    tmp = out.with_name(out.name + ".partial")
    with zipfile.ZipFile(tmp, "w") as zf:
        zf.writestr(_zinfo(src.jas_path.name, False),
                    json.dumps(jas_out, ensure_ascii=False, indent=2) + "\n", compresslevel=9)
        zf.writestr(_zinfo(f"{dir_name}/", True), b"")
        n_files = 0
        total = 0
        for rel, p in assets:
            if rel.endswith("/"):
                zf.writestr(_zinfo(f"{dir_name}/{rel}", True), b"")
                continue
            data = p.read_bytes()
            zf.writestr(_zinfo(f"{dir_name}/{rel}", False), data, compresslevel=9)
            n_files += 1
            total += len(data)
    tmp.replace(out)

    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    return {
        "ok": True,
        "jzip_path": str(out),
        "sha256": sha,
        "build_id": build_id,
        "build_id_key": BUILD_ID_KEY,
        "study_uuid": src.data.get("uuid"),
        "study_title": src.data.get("title"),
        "component_uuids": [c.get("uuid") for c in src.components],
        "asset_files": n_files,
        "asset_bytes": total,
        "warnings": report["warnings"],
    }


def build_jatos_study(source_dir: str, out_path: str = "", adopt_from: str = "",
                      component_map: list | None = None, components: list[dict] | None = None,
                      study_title: str = "", seed_from: str = "",
                      new_identity: bool = False) -> dict:
    """Package a study source directory into a deterministic .jzip.  Never raises.

    With ``adopt_from`` (a native export: .jzip or folder), the export is first merged into
    ``source_dir`` (see adopt.py), which keeps the study's identity and study input; the
    source is created on first use (from ``seed_from``, the study's JATOS export, when the study
    is already online).  ``component_map``, ``components``, ``study_title`` and ``seed_from``
    only apply to adoption.

    ``new_identity`` replaces the study, component and batch uuids in the SOURCE with new ones
    before packaging (previous .jas kept in ``<source>.identity-backup/``): only on explicit
    request, for a source that is really a different study than the one its uuids belong to.
    With ``adopt_from`` it applies to the first adoption only.
    """
    adopted = None
    renewed = None
    try:
        if adopt_from:
            adopted = adopt_into_source(source_dir, adopt_from, component_map=component_map,
                                        components=components, study_title=study_title,
                                        seed_from=seed_from or None, new_identity=new_identity)
        elif component_map is not None or components or study_title or seed_from:
            raise BuildRefused("component_map, components, study_title and seed_from only apply with "
                               "adopt_from.")
        elif new_identity:
            report = check_source(load_source(source_dir))
            if not report["ok"]:
                raise BuildRefused("The identity was not renewed because the source has errors: "
                                   + "; ".join(e["message"] for e in report["errors"]))
            renewed = renew_source_identity(source_dir)
        result = build_source(load_source(source_dir), out_path or None)
    except (BuildRefused, AdoptRefused, IdentityRefused) as exc:
        out = {"ok": False, "error": str(exc)}
        if adopted is not None:
            out["adopt"] = adopted
        if renewed is not None:
            out["identity"] = renewed
        return out
    except Exception as exc:  # never throw out of a tool handler
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    if adopted is not None:
        result["adopt"] = adopted
    if renewed is not None:
        result["identity"] = renewed
    result["summary"] = (f"{result['study_title']}: built {Path(result['jzip_path']).name} "
                         f"(build_id {result['build_id']}, {result['asset_files']} asset files, "
                         f"{len(result['warnings'])} warnings)"
                         + (f"; adopted {Path(adopt_from).name} into the source" if adopted else "")
                         + ("; the export's study uuid differs from the source's, see adopt.notes"
                            if (adopted or {}).get("uuid_mismatch") else "")
                         + ("; NEW IDENTITY written to the source" if renewed
                            or (adopted or {}).get("identity_renewed") else ""))
    return result
