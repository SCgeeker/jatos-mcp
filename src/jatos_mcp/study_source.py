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

"""Study source directory: the hand-over interface of jatos-mcp (spec `jatos-study`).

A study source directory is an unpacked JATOS study archive: exactly one ``*.jas`` file and
exactly one study assets directory named ``data.dirName``.

This module only *reads* a source directory and reports what it finds.  It does not judge
script types, does not touch the network and never writes.  ``check.py`` turns the findings
into errors/warnings and ``build.py`` packages a source that has no errors.

The rules mirrored here come from the JATOS 3.11.3 importer (``JATOS/JATOS`` at tag ``v3.11.3``),
so that an error reported by us is an error JATOS would raise too (paths as of that tag):

- ``modules/gui/app/services/gui/ImportExportService.java`` ``deserializeStudy``:
  exactly one top-level file whose name ends in ``jas``; ``moveStudyAssetsDir``: more than
  one top-level directory is rejected.
- ``modules/gui/app/services/gui/StudyDeserializer.java``: ``version`` 0, 2 or 3; the study
  lives under ``data``.
- ``StudyProperties.validate`` / ``ComponentProperties.validate`` / ``BatchProperties.validate``:
  titles, ``dirName``, ``htmlFilePath`` regex, JSON inputs, worker types.
- ``models/common/Study.java`` / ``Component.java``: ``studyInput`` / ``componentInput`` are
  JSON *text* stored in a string field, aliased as ``jsonData`` in older exports.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ── constants mirrored from JATOS ─────────────────────────────────────────────

#: StudyDeserializer accepts these serial versions; 3 is current (Study.SERIAL_VERSION).
SUPPORTED_JAS_VERSIONS = {0, 2, 3}
CURRENT_JAS_VERSION = 3

#: StudyProperties.INVALID_DIR_NAMES
INVALID_DIR_NAMES = {"jatos", "publix", "public", "assets", "study_assets_root", "study_assets"}

#: IOUtils.REGEX_ILLEGAL_IN_FILENAME (Java regex; translated, same character set)
_ILLEGAL_IN_FILENAME = re.compile(r"[\s*?\"\\\x00/,`<>|:~!§$%&^°]")

#: ComponentProperties.validate: "^[\\w\\d_-][\\w\\d/_-]*\\.[\\w\\d_-]+$" (Java \w is ASCII).
HTML_FILE_PATH_RE = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9/_-]*\.[A-Za-z0-9_-]+$", re.ASCII)

#: WorkerService.WORKER_TYPE_ALIASES (keys are lower-cased before lookup)
WORKER_TYPE_ALIASES = {
    "jatos", "ja", "personalsingle", "ps", "personalmultiple", "pm", "generalsingle", "gs",
    "generalmultiple", "gm", "mturk", "mt", "mturksandbox", "mts",
}

#: Jsoup.isValid(text, Safelist.none()) rejects any element; a tag-looking sequence is enough.
_HTML_TAG_RE = re.compile(r"<\s*/?\s*[A-Za-z!?]")

MAX_TITLE_LEN = 255

#: The reserved study-input key that carries the build identifier (design D5).
BUILD_ID_KEY = "jatos_mcp_build_id"

#: Study/Component JSON aliases: @JsonAlias({"studyInput", "jsonData"}) etc.
STUDY_INPUT_KEYS = ("studyInput", "jsonData")
COMPONENT_INPUT_KEYS = ("componentInput", "jsonData")
BATCH_INPUT_KEYS = ("batchInput", "jsonData")


def contains_html(text: Any) -> bool:
    return isinstance(text, str) and bool(_HTML_TAG_RE.search(text))


def dir_name_problems(dir_name: str) -> list[str]:
    """The reasons JATOS's StudyProperties.validate would refuse this dirName."""
    problems = []
    if not dir_name.strip():
        problems.append("is empty")
    if len(dir_name) > 255:
        problems.append("is longer than 255 characters")
    if _ILLEGAL_IN_FILENAME.search(dir_name):
        problems.append("contains a character JATOS does not allow in a file name")
    if dir_name in INVALID_DIR_NAMES:
        problems.append(f"is reserved by JATOS ({', '.join(sorted(INVALID_DIR_NAMES))})")
    return problems


# ── reading a source directory ────────────────────────────────────────────────

@dataclass
class Finding:
    """One problem found while reading.  ``level`` is 'error' or 'warning'."""
    level: str
    code: str
    message: str
    where: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        d = {"code": self.code, "message": self.message}
        if self.where:
            d.update(self.where)
        return d


@dataclass
class StudySource:
    root: Path
    jas_path: Path | None = None
    jas_text: str | None = None
    jas: dict | None = None
    assets_dir: Path | None = None
    top_level_dirs: list[Path] = field(default_factory=list)
    top_level_other: list[Path] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)

    @property
    def data(self) -> dict:
        return (self.jas or {}).get("data") or {}

    @property
    def components(self) -> list[dict]:
        comps = self.data.get("componentList")
        return comps if isinstance(comps, list) else []

    def error(self, code: str, message: str, **where: Any) -> None:
        self.findings.append(Finding("error", code, message, where))

    def warn(self, code: str, message: str, **where: Any) -> None:
        self.findings.append(Finding("warning", code, message, where))

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.level == "error"]


def input_key(obj: dict, keys: tuple[str, ...]) -> str | None:
    """Which alias of a JSON-input field the JAS uses; None when absent."""
    for k in keys:
        if k in obj:
            return k
    return None


def load_source(path: str | os.PathLike) -> StudySource:
    """Read a study source directory.  Never raises for content problems; records findings."""
    root = Path(path)
    src = StudySource(root=root)
    if not root.is_dir():
        src.error("SOURCE_NOT_DIR", f"Study source directory not found: {root}", path=str(root))
        return src

    entries = sorted(root.iterdir(), key=lambda p: p.name)
    # JATOS: ioUtils.findFiles(tempDir, "", "jas") -> top level, name ends with "jas".
    jas_files = [p for p in entries if p.name.endswith("jas") and not p.is_dir()]
    src.top_level_dirs = [p for p in entries if p.is_dir()]
    src.top_level_other = [p for p in entries if not p.is_dir() and p not in jas_files]

    if not jas_files:
        src.error("JAS_MISSING", f"No .jas file at the top level of {root}. A study source directory "
                  "needs exactly one (JATOS rejects the archive otherwise).", path=str(root))
        return src
    if len(jas_files) > 1:
        names = [p.name for p in jas_files]
        src.error("JAS_MULTIPLE", f"More than one .jas file: {', '.join(names)}. JATOS accepts "
                  "exactly one per archive; remove all but one.", files=names)
        return src

    src.jas_path = jas_files[0]
    try:
        src.jas_text = src.jas_path.read_text("utf-8")
        src.jas = json.loads(src.jas_text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        src.error("JAS_UNPARSEABLE", f"{src.jas_path.name} is not valid UTF-8 JSON: {exc}",
                  file=src.jas_path.name)
        src.jas = None
        return src

    if not isinstance(src.jas, dict) or not isinstance(src.jas.get("data"), dict):
        src.error("JAS_NO_DATA", f"{src.jas_path.name} has no 'data' object: the study's properties "
                  "must be under data (StudyDeserializer).", file=src.jas_path.name)
        return src

    version = src.jas.get("version")
    try:
        version_int = int(version)
    except (TypeError, ValueError):
        version_int = None
    if version_int not in SUPPORTED_JAS_VERSIONS:
        src.error("JAS_VERSION", f"{src.jas_path.name} has version {version!r}; JATOS imports "
                  "version 0, 2 or 3.", file=src.jas_path.name, version=version)
    elif version_int != CURRENT_JAS_VERSION:
        src.warn("JAS_VERSION_OLD", f"{src.jas_path.name} has legacy version {version!r}; JATOS still "
                 "imports it, but the current format is \"3\". Re-export from JATOS to upgrade.",
                 file=src.jas_path.name, version=version)

    dir_name = src.data.get("dirName")
    if isinstance(dir_name, str) and dir_name and (root / dir_name).is_dir() and not (root / dir_name).is_symlink():
        src.assets_dir = root / dir_name
    elif len(src.top_level_dirs) == 1 and not src.top_level_dirs[0].is_symlink():
        # JATOS moves the only directory of an archive into place under data.dirName
        # (ImportExportService.moveStudyAssetsDir), so a different name is not a rejection.
        # jsPsych Builder exports look like this (dirName "experiment_0.1.0", folder "experiment").
        src.assets_dir = src.top_level_dirs[0]
    return src


def iter_asset_files(assets_dir: Path):
    """Yield (relative posix path, Path) for every entry under the assets dir, sorted.

    Directories are yielded too (rel path ends with '/'), so empty directories survive packaging.
    Symlinks are yielded as-is; callers decide (check reports them as errors).
    """
    out = []
    for dirpath, dirnames, filenames in os.walk(assets_dir, followlinks=False):
        d = Path(dirpath)
        for name in dirnames:
            p = d / name
            rel = p.relative_to(assets_dir).as_posix()
            out.append((rel + ("" if p.is_symlink() else "/"), p))
        for name in filenames:
            p = d / name
            out.append((p.relative_to(assets_dir).as_posix(), p))
    out.sort(key=lambda t: t[0])
    return out


def resolve_inside(assets_dir: Path, rel: str) -> Path | None:
    """Resolve ``rel`` under ``assets_dir``; None if it would leave the directory."""
    base = assets_dir.resolve()
    target = (assets_dir / rel).resolve()
    try:
        target.relative_to(base)
    except ValueError:
        return None
    return target
