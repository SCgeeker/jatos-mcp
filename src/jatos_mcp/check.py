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

"""``check_jatos_study``: static deployment-layer checks of a study source directory.

Two levels (openspec: add-jatos-study-toolset, design D3; spec ``jatos-study``):

- **errors**: JATOS would reject the archive, or the study is broken on arrival
  (missing identity, missing component page, path escaping the assets directory).
- **warnings**: ``jatos.js`` wiring that a textual scan cannot settle.  Authoring frameworks
  (OSWeb, lab.js, PsychoJS ...) wrap the ``jatos.*`` calls in their own libraries, so "not found"
  is not "not there".  A warning is never a runtime verdict; running the study is the job of the
  script-type toolset, not of this one.

``ok`` is true exactly when ``errors`` is empty.  Never raises on content problems.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

try:
    from .study_source import (
        BATCH_INPUT_KEYS, BUILD_ID_KEY, COMPONENT_INPUT_KEYS, HTML_FILE_PATH_RE, MAX_TITLE_LEN,
        STUDY_INPUT_KEYS, WORKER_TYPE_ALIASES, StudySource, contains_html, dir_name_problems,
        input_key, iter_asset_files, load_source, resolve_inside,
    )
except ImportError:  # started as a script: no parent package (BUG-019)
    from study_source import (  # type: ignore[no-redef]
        BATCH_INPUT_KEYS, BUILD_ID_KEY, COMPONENT_INPUT_KEYS, HTML_FILE_PATH_RE, MAX_TITLE_LEN,
        STUDY_INPUT_KEYS, WORKER_TYPE_ALIASES, StudySource, contains_html, dir_name_problems,
        input_key, iter_asset_files, load_source, resolve_inside,
    )

# ── what the wiring scan looks for (jatos.org "jatos.js Reference") ───────────

#: jatos.js API function names a call can name, after ``jatos.`` or an alias of it.
_SUBMIT_FNS = (r"submitResultData|appendResultData|uploadResultFile|startNextComponent|"
               r"startLastComponent|startComponent\w*|endStudy\w*")
_END_FNS = r"endStudy\w*|abortStudy\w*|startNextComponent|startLastComponent|startComponent\w*"

#: <script src="...jatos.js">: JATOS serves jatos.js itself; any path ending in jatos.js counts,
#: including JATOS's own absolute /assets/javascripts/jatos.js that OSWeb exports use.
JATOS_JS_RE = re.compile(r"""<script\b[^>]*\bsrc\s*=\s*["']?[^"'\s>]*jatos\.js\b""", re.I)
#: jatos.js loaded at run time: a string literal naming it, e.g. PsychoJS's
#: ``../jatos.js`` from a page in an assets subfolder: the component URL has no such parent, so the
#: library is not found (verified on JATOS 3.11.3, 2026-12-15). Only the bare library name is meant;
#: ``../js/jatos.js`` may be a study's own file.
JATOS_JS_PARENT_RE = re.compile(r"""^(?:\./)?(?:\.\./)+jatos(?:\.min)?\.js$""")

#: ``jQuery.getScript("jatos.js")`` or a script element built in code.
JATOS_JS_RUNTIME_RE = re.compile(r"""["'`][^"'`\s]*jatos\.js["'`]""")
#: ``x = jatos`` / ``x = window.jatos``: an alias later used as ``x.submitResultData(...)``
#: (the Ouvrai example does ``jatosApi = window.jatos``).
JATOS_ALIAS_RE = re.compile(r"""\b([A-Za-z_$][\w$]*)\s*=\s*(?:window\s*\.\s*)?jatos\b(?!\s*[.\w$(\[])""")
#: Resource-loading attributes in HTML.  <a href> is navigation, not loading, so it is skipped.
RESOURCE_ATTR_RE = re.compile(
    r"""<(script|link|img|source|iframe|audio|video|embed|track|input)\b[^>]*?"""
    r"""\b(src|href)\s*=\s*["']([^"']*)["']""", re.I | re.S)

SCANNED_SUFFIXES = {".html", ".htm", ".js", ".mjs", ".cjs", ".jsx", ".ts"}
HTML_SUFFIXES = {".html", ".htm"}
#: Larger files are not read for the wiring scan (bundled media, giant vendor maps).
MAX_SCAN_BYTES = 20 * 1024 * 1024


def _check_title(src: StudySource, obj: dict, what: str, **where) -> None:
    title = obj.get("title")
    if not isinstance(title, str) or not title.strip():
        src.error("TITLE_MISSING", f"{what} has no title (JATOS requires one).", **where)
        return
    if len(title) > MAX_TITLE_LEN:
        src.error("TITLE_TOO_LONG", f"{what} title is longer than {MAX_TITLE_LEN} characters.", **where)
    if contains_html(title):
        src.error("HTML_NOT_ALLOWED", f"{what} title contains HTML, which JATOS rejects.",
                  field="title", **where)


def _check_no_html(src: StudySource, obj: dict, keys: tuple[str, ...], what: str, **where) -> None:
    for key in keys:
        if contains_html(obj.get(key)):
            src.error("HTML_NOT_ALLOWED", f"{what} field '{key}' contains HTML, which JATOS rejects.",
                      field=key, **where)


def _check_json_input(src: StudySource, obj: dict, keys: tuple[str, ...], what: str, **where) -> None:
    present = [k for k in keys if k in obj]
    if len(present) > 1 and any(obj.get(k) not in (None, "") for k in present):
        src.error("INPUT_AMBIGUOUS", f"{what} has both '{present[0]}' and '{present[1]}'. JATOS reads "
                  "them as one field (aliases); keep only one.", fields=present, **where)
    for key in present:
        value = obj.get(key)
        if value is None or value == "":
            continue
        if not isinstance(value, str):
            src.error("INPUT_NOT_TEXT", f"{what} field '{key}' must be JSON *text* (a string), "
                      f"not a JSON {type(value).__name__}; JATOS stores it in a text field.",
                      field=key, **where)
            continue
        try:
            json.loads(value)
        except json.JSONDecodeError as exc:
            src.error("INPUT_INVALID_JSON", f"{what} field '{key}' is not valid JSON: {exc}",
                      field=key, **where)


def _check_study(src: StudySource) -> None:
    data = src.data
    jas = src.jas_path.name
    # identity
    uuid = data.get("uuid")
    if not isinstance(uuid, str) or not uuid.strip():
        src.error("STUDY_UUID_MISSING", f"The study has no uuid. Add \"uuid\" under \"data\" in {jas}; "
                  "packaging never generates one (the overwrite gate could never match).",
                  file=jas, field="data.uuid")
    elif contains_html(uuid):
        src.error("HTML_NOT_ALLOWED", "The study uuid contains HTML.", field="data.uuid")
    _check_title(src, data, "The study", file=jas)
    _check_no_html(src, data, ("description", "comments", "endRedirectUrl", "studyEntryMsg"), "The study")
    msg = data.get("studyEntryMsg")
    if isinstance(msg, str) and len(msg.encode("utf-8")) > 1000:
        src.error("STUDY_ENTRY_MSG_TOO_LONG", "studyEntryMsg is longer than 1000 bytes.")
    _check_json_input(src, data, STUDY_INPUT_KEYS, "The study")

    # assets directory
    dir_name = data.get("dirName")
    dirs = [p.name for p in src.top_level_dirs]
    if not isinstance(dir_name, str) or not dir_name:
        src.error("DIRNAME_MISSING", f"{jas} has no data.dirName (the study assets directory name).",
                  file=jas, field="data.dirName")
    else:
        for problem in dir_name_problems(dir_name):
            src.error("DIRNAME_INVALID", f"dirName '{dir_name}' {problem}.", dir_name=dir_name)
        if src.assets_dir is not None and src.assets_dir.name != dir_name:
            src.warn("DIRNAME_MISMATCH", f"data.dirName is '{dir_name}' but the only directory is "
                     f"'{src.assets_dir.name}'. JATOS renames the only directory to dirName on import, "
                     "and build_jatos_study packages it under dirName, so this works; rename the folder "
                     "to keep the source tidy.", dir_name=dir_name, found=src.assets_dir.name)
        if src.assets_dir is None:
            if (src.root / dir_name).is_symlink():
                src.error("SYMLINK", f"The assets directory '{dir_name}' is a symbolic link; packaging "
                          "would copy content from outside the source.", path=dir_name)
            else:
                src.error("ASSETS_DIR_MISSING", f"No study assets directory '{dir_name}' next to {jas}.",
                          dir_name=dir_name, found=dirs)
    if len(dirs) > 1:
        src.error("DIRS_MULTIPLE", f"More than one top-level directory ({', '.join(dirs)}). JATOS "
                  "rejects an archive with more than one; only the study assets directory belongs here.",
                  found=dirs)
    for p in src.top_level_other:
        src.warn("TOP_LEVEL_FILE_IGNORED", f"'{p.name}' is next to the .jas file, outside the assets "
                 "directory. JATOS ignores it and build_jatos_study does not package it.", path=p.name)

    # batches (optional in a JAS)
    batches = data.get("batchList")
    if batches is not None and not isinstance(batches, list):
        src.error("BATCHLIST_INVALID", "data.batchList must be a list.")
        batches = []
    for i, b in enumerate(batches or []):
        if not isinstance(b, dict):
            src.error("BATCH_INVALID", f"batchList[{i}] is not an object.", batch_index=i)
            continue
        what = f"Batch '{b.get('title') or i}'"
        _check_title(src, b, what, batch_index=i)
        _check_no_html(src, b, ("comments",), what, batch_index=i)
        _check_json_input(src, b, BATCH_INPUT_KEYS, what, batch_index=i)
        for key in ("maxActiveMembers", "maxTotalMembers", "maxTotalWorkers"):
            v = b.get(key)
            if isinstance(v, int) and v < 1:
                src.error("BATCH_LIMIT_INVALID", f"{what}: {key} must be at least 1.", batch_index=i)
        if isinstance(b.get("maxActiveMembers"), int) and isinstance(b.get("maxTotalMembers"), int) \
                and b["maxTotalMembers"] < b["maxActiveMembers"]:
            src.error("BATCH_LIMIT_INVALID", f"{what}: maxTotalMembers is below maxActiveMembers.",
                      batch_index=i)
        for wt in b.get("allowedWorkerTypes") or []:
            if not isinstance(wt, str) or wt.lower() not in WORKER_TYPE_ALIASES:
                src.error("WORKER_TYPE_UNKNOWN", f"{what}: unknown worker type {wt!r}.", batch_index=i)


def _check_components(src: StudySource) -> list[dict]:
    comps_raw = src.data.get("componentList")
    if not isinstance(comps_raw, list):
        src.error("COMPONENTLIST_INVALID", "data.componentList is missing or not a list.",
                  field="data.componentList")
        return []
    if not comps_raw:
        src.warn("NO_COMPONENTS", "The study has no components; participants would have nothing to run.")
    seen: dict[str, str] = {}
    report = []
    for i, c in enumerate(comps_raw):
        if not isinstance(c, dict):
            src.error("COMPONENT_INVALID", f"componentList[{i}] is not an object.", component_index=i)
            continue
        title = c.get("title") if isinstance(c.get("title"), str) else f"#{i}"
        what = f"Component '{title}'"
        where = {"component": title, "component_index": i}
        uuid = c.get("uuid")
        if not isinstance(uuid, str) or not uuid.strip():
            src.error("COMPONENT_UUID_MISSING", f"{what} has no uuid. Add one in the .jas: JATOS pairs "
                      "components by uuid when it updates a study in place.", **where)
        elif uuid in seen:
            src.error("COMPONENT_UUID_DUPLICATE", f"Components '{seen[uuid]}' and '{title}' share uuid "
                      f"{uuid}.", components=[seen[uuid], title], uuid=uuid)
        else:
            seen[uuid] = title
        _check_title(src, c, what, **where)
        _check_no_html(src, c, ("comments",), what, **where)
        _check_json_input(src, c, COMPONENT_INPUT_KEYS, what, **where)

        entry = {"title": title, "uuid": uuid, "html_file_path": c.get("htmlFilePath"),
                 "active": c.get("active", True), "loads_jatos_js": None}
        report.append(entry)
        path = c.get("htmlFilePath")
        if not isinstance(path, str) or not path.strip():
            src.error("HTML_PATH_MISSING", f"{what} has no htmlFilePath: there is no page to run.", **where)
            continue
        if src.assets_dir is not None and resolve_inside(src.assets_dir, path) is None \
                or path.startswith("/") or ".." in Path(path).parts:
            src.error("HTML_PATH_ESCAPES", f"{what}: htmlFilePath '{path}' points outside the study "
                      "assets directory.", path=path, **where)
            continue
        if not HTML_FILE_PATH_RE.match(path):
            src.error("HTML_PATH_INVALID", f"{what}: htmlFilePath '{path}' does not match the path "
                      "pattern JATOS accepts (letters, digits, _ - / and one extension).", path=path, **where)
        if src.assets_dir is None:
            continue
        target = src.assets_dir / path
        if not target.is_file():
            src.error("HTML_FILE_MISSING", f"{what}: '{path}' does not exist in the assets directory "
                      f"'{src.assets_dir.name}' (participants would get 404).", path=path, **where)
            continue
        text = target.read_text("utf-8", errors="replace")
        entry["loads_jatos_js"] = "script_tag" if JATOS_JS_RE.search(text) else None
    return report


def _warn_missing_jatos_js(src: StudySource, components: list[dict], runtime_load: bool) -> None:
    """NO_JATOS_JS only for a component without <script src=...jatos.js> when no asset loads
    jatos.js at run time either (decided after the asset scan)."""
    for i, entry in enumerate(components):
        if entry["loads_jatos_js"] is not None or not isinstance(entry.get("html_file_path"), str):
            continue
        if src.assets_dir is None or not (src.assets_dir / entry["html_file_path"]).is_file():
            continue
        if runtime_load:
            entry["loads_jatos_js"] = "runtime"
            continue
        entry["loads_jatos_js"] = False
        src.warn("NO_JATOS_JS", f"Component '{entry['title']}': '{entry['html_file_path']}' has no "
                 "<script src=\"jatos.js\"> and no asset loads jatos.js at run time. Fine if a builder "
                 "injects it; otherwise jatos.* is undefined and no data arrives.",
                 path=entry["html_file_path"], component=entry["title"])


def _scan_assets(src: StudySource) -> dict:
    texts: list[tuple[str, Path, str]] = []
    for rel, p in iter_asset_files(src.assets_dir):
        if p.is_symlink():
            src.error("SYMLINK", f"'{rel}' is a symbolic link; packaging would copy content from outside "
                      "the source. Replace it with the file itself.", path=rel)
            continue
        if rel.endswith("/") or p.suffix.lower() not in SCANNED_SUFFIXES:
            continue
        try:
            if p.stat().st_size > MAX_SCAN_BYTES:
                continue
            texts.append((rel, p, p.read_text("utf-8", errors="replace")))
        except OSError:
            continue

    # pass 1: names that hold the jatos object
    aliases = {"jatos"}
    for _, _, text in texts:
        aliases.update(m.group(1) for m in JATOS_ALIAS_RE.finditer(text))
    names = "|".join(sorted(re.escape(a) for a in aliases))
    submit_re = re.compile(rf"(?<![\w$])(?:{names})\s*\.\s*({_SUBMIT_FNS})\b")
    end_re = re.compile(rf"(?<![\w$])(?:{names})\s*\.\s*({_END_FNS})\b")

    # pass 2: calls, runtime loading of jatos.js, build id, resource paths
    submit, end = set(), set()
    build_id_read = runtime_load = False
    for rel, p, text in texts:
        submit.update(m.group(1) for m in submit_re.finditer(text))
        end.update(m.group(1) for m in end_re.finditer(text))
        build_id_read = build_id_read or BUILD_ID_KEY in text
        if p.suffix.lower() in HTML_SUFFIXES:
            # a <script src> is not a run-time load; strip tags' src before looking for literals
            runtime_load = runtime_load or bool(JATOS_JS_RUNTIME_RE.search(JATOS_JS_RE.sub("", text)))
        else:
            runtime_load = runtime_load or bool(JATOS_JS_RUNTIME_RE.search(text))
        if p.suffix.lower() in HTML_SUFFIXES:
            for m in RESOURCE_ATTR_RE.finditer(text):
                value = m.group(3).strip()
                if value.endswith("jatos.js"):
                    if JATOS_JS_PARENT_RE.match(value):
                        src.warn("JATOS_JS_PARENT_PATH", f"'{rel}' loads the JATOS library as '{value}'. "
                                 "JATOS serves every component at /publix/<study result>/<component uuid>/"
                                 "start, whatever folder its file is in, so a path that goes up a level "
                                 "is not found (404). Write \"jatos.js\" instead.", path=rel, url=value)
                    continue  # JATOS serves jatos.js on every server
                if value.startswith("http://"):
                    src.warn("PLAIN_HTTP", f"'{rel}' loads '{value}' over plain http://; browsers block it "
                             "on an https JATOS page (mixed content).", path=rel, url=value)
                elif value.startswith("/") and not value.startswith("//"):
                    src.warn("ABSOLUTE_PATH", f"'{rel}' loads '{value}' by absolute path; it breaks when "
                             "the study moves to another server or assets directory.", path=rel, url=value)
    if not submit:
        src.warn("NO_SUBMIT_CALL", "No asset calls a jatos.js function that sends result data "
                 "(submitResultData, appendResultData, uploadResultFile, or startNextComponent/"
                 "endStudy with data). Fine if a framework wraps it; otherwise no data is stored.")
    if not end:
        src.warn("NO_END_CALL", "No asset calls a jatos.js function that ends the study or moves to "
                 "another component (endStudy*, abortStudy*, startNextComponent ...). Fine if a framework "
                 "wraps it; otherwise the study never finishes.")
    if not build_id_read:
        src.warn("BUILD_ID_NOT_READ", f"No asset mentions '{BUILD_ID_KEY}'. build_jatos_study puts the "
                 f"build identifier in jatos.studyInput.{BUILD_ID_KEY}; record it with each result so "
                 "data from before and after an in-place update can be told apart.")
    return {"files_scanned": len(texts), "submit_calls": sorted(submit), "end_calls": sorted(end),
            "build_id_read": build_id_read, "jatos_aliases": sorted(aliases - {"jatos"}),
            "jatos_js_runtime_load": runtime_load}


def check_source(src: StudySource) -> dict:
    """Run every check on an already loaded source.  Used by build to share one read."""
    components: list[dict] = []
    wiring: dict | None = None
    if src.jas is not None and isinstance(src.jas.get("data"), dict):
        _check_study(src)
        components = _check_components(src)
        if src.assets_dir is not None:
            wiring = _scan_assets(src)
            _warn_missing_jatos_js(src, components, wiring["jatos_js_runtime_load"])
    errors = [f.as_dict() for f in src.findings if f.level == "error"]
    warnings = [f.as_dict() for f in src.findings if f.level == "warning"]
    data = src.data
    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "study": {
            "title": data.get("title"),
            "uuid": data.get("uuid"),
            "dir_name": data.get("dirName"),
            "jas_file": src.jas_path.name if src.jas_path else None,
            "group_study": bool(data.get("groupStudy")),
            "component_count": len(components),
        } if src.jas is not None else None,
        "components": components,
        "wiring": wiring,
    }


def check_jatos_study(source_dir: str) -> dict:
    """Check a study source directory (an unpacked .jzip).  See module docstring."""
    try:
        result = check_source(load_source(source_dir))
    except Exception as exc:  # never throw out of a tool handler
        return {"ok": False, "errors": [{"code": "CHECK_FAILED", "message": f"{type(exc).__name__}: {exc}"}],
                "warnings": [], "study": None, "components": [], "wiring": None}
    n_e, n_w = len(result["errors"]), len(result["warnings"])
    title = (result["study"] or {}).get("title") or source_dir
    result["summary"] = (f"{title}: {'OK' if result['ok'] else 'NOT deployable'} "
                         f"({n_e} error{'s' * (n_e != 1)}, {n_w} warning{'s' * (n_w != 1)})")
    return result
