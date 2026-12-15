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

"""Identity of a study source compared with a JATOS server, and renewing it on request.

JATOS treats the three kinds of uuid differently on import (ImportExportService, JATOS 3.11):

- a study uuid that is on the server means "the same study": the import overwrites it;
- a component uuid that belongs to ANOTHER study is refused with 403, after the upload;
- a batch uuid that another study uses is not pre-checked: the import fails with HTTP 500 on the
  database's unique index BATCH(UUID).  The transaction is rolled back, but the already moved
  assets directory stays on the server's disk as an orphan (seen on JATOS 3.11.2, 2026-12-15;
  the entity model alone shows no unique constraint, which is why this is recorded here).

Native exporters cause the opposite problem (a new uuid on every export of the same study).
``identity_report`` puts both directions in one place:

==========================  ===============================  ================================
                            uuid on the server               uuid not on the server
==========================  ===============================  ================================
really the same study       ``update`` (in-place update)     ``new_same_title`` (re-export:
                                                             adopt with seed_from)
really a different study    ``update_title_differs`` or a    ``new`` (fresh import)
                            component / batch collision
                            (renew the identity)
==========================  ===============================  ================================

The report only sees the studies the token's user is a member of; a collision with someone
else's study is still caught by JATOS itself (403).

``renew_identity`` follows the rule adoption already has for a missing uuid: identity is made
once, on request, and written to the SOURCE (never only into a package).
"""

from __future__ import annotations

import copy
import json
import shutil
import uuid as _uuid
from pathlib import Path

try:
    from .study_source import BUILD_ID_KEY
except ImportError:  # started as a script: no parent package (BUG-019)
    from study_source import BUILD_ID_KEY  # type: ignore[no-redef]


def _norm_title(t) -> str:
    return (t or "").strip().casefold() if isinstance(t, str) else ""


def _ref(study: dict) -> dict:
    return {"id": study.get("id"), "uuid": study.get("uuid"), "title": study.get("title")}


def _uuid_owners(studies: list, key: str) -> dict:
    """uuid -> list of studies holding it, for ``components`` or ``batches``."""
    owners: dict = {}
    for s in studies:
        for item in s.get(key) or []:
            u = item.get("uuid") if isinstance(item, dict) else None
            if u:
                owners.setdefault(u, []).append(s)
    return owners


def _classify(uuid, owners: dict, study_uuid) -> tuple[str, list]:
    held = owners.get(uuid) or []
    others = [s for s in held if s.get("uuid") != study_uuid]
    if others:
        return "other_study", [_ref(s) for s in others]
    return ("same_study" if held else "unused"), []


def identity_report(src_data: dict, studies: list) -> dict:
    """Compare a source's identity with the server's study list (GET /studies/properties).

    Pure: no network.  ``studies`` entries carry id, uuid, title and, when the server sends
    them, ``locked``, ``dirName``, ``components`` and ``batches`` (id + uuid each).
    """
    study_uuid = src_data.get("uuid")
    title = src_data.get("title")
    online = next((s for s in studies if s.get("uuid") == study_uuid), None)
    twins = [_ref(s) for s in studies
             if s.get("uuid") != study_uuid and _norm_title(title)
             and _norm_title(s.get("title")) == _norm_title(title)]

    comp_owners = _uuid_owners(studies, "components")
    batch_owners = _uuid_owners(studies, "batches")
    components, batches, collisions = [], [], []
    for c in src_data.get("componentList") or []:
        if not isinstance(c, dict):
            continue
        status, owners = _classify(c.get("uuid"), comp_owners, study_uuid)
        components.append({"uuid": c.get("uuid"), "title": c.get("title"), "status": status,
                           "owners": owners})
        if status == "other_study":
            collisions.append({"kind": "component", "uuid": c.get("uuid"), "title": c.get("title"),
                               "owners": owners})
    for b in src_data.get("batchList") or []:
        if not isinstance(b, dict) or not b.get("uuid"):
            continue
        status, owners = _classify(b.get("uuid"), batch_owners, study_uuid)
        batches.append({"uuid": b.get("uuid"), "title": b.get("title"), "status": status,
                        "owners": owners})
        if status == "other_study":
            collisions.append({"kind": "batch", "uuid": b.get("uuid"), "title": b.get("title"),
                               "owners": owners})

    title_differs = bool(online is not None and _norm_title(title)
                         and _norm_title(online.get("title")) != _norm_title(title))
    if online is not None:
        combination = "update_title_differs" if title_differs else "update"
    else:
        combination = "new_same_title" if twins else "new"

    dir_name = src_data.get("dirName")
    dir_users = [_ref(s) for s in studies
                 if dir_name and s.get("dirName") == dir_name and s.get("uuid") != study_uuid]

    advice = []
    if any(c["kind"] == "component" for c in collisions):
        advice.append("A component uuid of the source belongs to another study on this server; JATOS "
                      "refuses such an import (403). If this source is a different study (a copied "
                      "source, an example used as a starting point), give it its own identity with "
                      "build_jatos_study(new_identity=True).")
    if any(c["kind"] == "batch" for c in collisions):
        advice.append("A batch uuid of the source is also used by another study. JATOS fails such a "
                      "first import with HTTP 500 (unique index on batch uuid) and leaves an orphan "
                      "assets directory on the server's disk. Renew the identity "
                      "with build_jatos_study(new_identity=True) before a first import.")
    if combination == "update_title_differs":
        advice.append(f"The study uuid is on the server under another title ({online.get('title')!r} vs "
                      f"{title!r}). If these are two different studies that share a uuid, do not "
                      "overwrite: renew this source's identity with build_jatos_study(new_identity=True).")
    if combination == "new_same_title":
        advice.append("No study has this uuid, but one has the same title. This is what a native "
                      "re-export looks like (new uuid per export): adopt it into the study's source "
                      "with seed_from instead of importing a second study.")
    if dir_users and online is None:
        advice.append(f"The assets directory name {dir_name!r} is already used by another study; JATOS "
                      "will add a suffix (e.g. _2) on import.")

    return {
        "study_uuid": study_uuid,
        "title": title,
        "combination": combination,
        "online_study": ({**_ref(online), "locked": online.get("locked"),
                          "dirName": online.get("dirName")} if online is not None else None),
        "same_title_studies": twins,
        "components": components,
        "batches": batches,
        "collisions": collisions,
        "dir_name": {"source": dir_name, "used_by_other_studies": dir_users},
        "advice": advice,
        "visibility_note": "Only studies this token's user is a member of are compared; a collision "
                           "with another user's study is still refused by JATOS itself.",
    }


def online_component_report(detail: dict, src_components: list, result_counts: dict | None) -> list:
    """Online components and what an import of this source means for each.

    ``detail``: GET /studies/{id}/properties?withComponentProperties=true.  ``result_counts``:
    component id -> number of component results, or None when the count could not be read.
    """
    src_uuids = {c.get("uuid") for c in src_components if isinstance(c, dict)}
    out = []
    for c in detail.get("components") or []:
        if not isinstance(c, dict):
            continue
        in_source = c.get("uuid") in src_uuids
        active = c.get("active", True) is not False
        n = None if result_counts is None else int(result_counts.get(c.get("id"), 0))
        if in_source:
            advice = "paired with the source by uuid"
        elif n is None:
            advice = "not in the source; result count unknown, keep it"
        elif n > 0:
            advice = f"not in the source; has {n} result(s), keep it"
        elif active:
            advice = "not in the source and active; an import turns it inactive"
        else:
            advice = "not in the source, inactive and without results; can be deleted"
        out.append({"id": c.get("id"), "uuid": c.get("uuid"), "title": c.get("title"),
                    "active": active, "in_source": in_source, "results": n, "advice": advice})
    return out


def deployer_signal(detail: dict, src_components: list) -> dict:
    """Signs that the study was last deployed by something other than this toolset.

    A hint, never a gate: before the first deployment by this toolset the online study has no
    build id either.
    """
    raw = detail.get("studyInput", detail.get("jsonData"))
    try:
        value = json.loads(raw) if isinstance(raw, str) and raw.strip() else raw
    except ValueError:
        value = None
    online_build_id = value.get(BUILD_ID_KEY) if isinstance(value, dict) else None
    src_uuids = {c.get("uuid") for c in src_components if isinstance(c, dict)}
    extra_active = [c.get("title") for c in detail.get("components") or []
                    if isinstance(c, dict) and c.get("active", True) is not False
                    and c.get("uuid") not in src_uuids]
    reasons = []
    if not online_build_id:
        reasons.append(f"the online study input has no {BUILD_ID_KEY}")
    if extra_active:
        reasons.append(f"{len(extra_active)} active online component(s) are not in the source: "
                       f"{extra_active}")
    return {"online_build_id": online_build_id,
            "possibly_other_deployer": bool(reasons),
            "reasons": reasons,
            "note": ("One study should have one deployer. A native publish (e.g. OSWeb's Publish to "
                     "JATOS) between two imports replaces the study input and adds components."
                     if reasons else "")}


class IdentityRefused(Exception):
    """Content problem that stops renewing the identity; the message is for the user."""


def renew_jas_identity(jas: dict) -> dict:
    """Replace the study uuid, every component uuid and every batch uuid in place -> old/new map."""
    data = jas["data"]
    mapping = {"study": {"old": data.get("uuid"), "new": str(_uuid.uuid4())},
               "components": [], "batches": []}
    data["uuid"] = mapping["study"]["new"]
    for c in data.get("componentList") or []:
        if isinstance(c, dict):
            new = str(_uuid.uuid4())
            mapping["components"].append({"title": c.get("title"), "old": c.get("uuid"), "new": new})
            c["uuid"] = new
    for b in data.get("batchList") or []:
        if isinstance(b, dict):
            new = str(_uuid.uuid4())
            mapping["batches"].append({"title": b.get("title"), "old": b.get("uuid"), "new": new})
            b["uuid"] = new
    return mapping


NEW_IDENTITY_NOTE = (
    "The source now has a new identity. To JATOS it is a NEW study: it has no connection to the "
    "results, links, batches or batch sessions of the study that had the old uuids, and importing "
    "it never updates that study.")


def renew_source_identity(source_dir: str | Path) -> dict:
    """Give an existing study source a new identity, written to its .jas.  Raises IdentityRefused.

    The previous .jas is kept in ``<source>.identity-backup/``.
    """
    try:
        from .study_source import load_source
    except ImportError:  # started as a script (BUG-019)
        from study_source import load_source  # type: ignore[no-redef]
    source = Path(source_dir)
    if not source.is_dir():
        raise IdentityRefused(f"Not a study source directory: {source}")
    src = load_source(source)
    if src.jas_path is None or not isinstance(getattr(src, "jas", None), dict) \
            or not isinstance(src.jas.get("data"), dict):
        raise IdentityRefused("The source has no readable .jas, so there is no identity to renew. "
                              "Create the source first (build_jatos_study with adopt_from).")
    jas = copy.deepcopy(src.jas)
    mapping = renew_jas_identity(jas)
    backup = source.parent / f"{source.name}.identity-backup"
    backup.mkdir(exist_ok=True)
    shutil.copy2(src.jas_path, backup / src.jas_path.name)
    src.jas_path.write_text(json.dumps(jas, ensure_ascii=False, indent=2) + "\n", "utf-8")
    return {"renewed": mapping, "backup_dir": str(backup), "jas_file": src.jas_path.name,
            "note": NEW_IDENTITY_NOTE}
