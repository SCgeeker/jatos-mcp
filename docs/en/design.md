# Design — add-jatos-study-toolset

> English translation of
> [`openspec/changes/archive/2026-12-30-add-jatos-study-toolset/design.md`](../../openspec/changes/archive/2026-12-30-add-jatos-study-toolset/design.md).
> The original is authoritative; if the two differ, follow the original.

Each item is marked with a status: **ruled** (the user has ruled on it, or it carries over accepted
behaviour), **proposed** (this proposal's recommendation, awaiting your confirmation), **to verify**
(needs testing).

## D1 (proposed) The hand-over interface is JATOS's own `.jas`; no new manifest is invented

A study source directory is what an unpacked `.jzip` looks like:

```
my-study/
├── my-study.jas          # JATOS's study properties file (JSON, "version": "3")
└── <dirName>/            # study assets: HTML, JS, CSS, media
    ├── index.html        # the file componentList[i].htmlFilePath points to
    └── …
```

Reasons:

- **No conversion**: a study exported from the JATOS GUI, and each of the 46 official examples on
  jatos.org, is a valid source directory once unzipped.
- **No second source of truth**: a custom manifest would need a "custom → `.jas`" mapping to be
  maintained, and both sides would have to follow every JATOS field change.
- Validity of a `.jas` has an authoritative basis: this fork's JATOS import code
  (`ImportExportService`, `StudyDeserializer`, `*Properties.validate`). The implementation copies these
  rules directly (see the source notes in `src/jatos_mcp/study_source.py`) and does not follow
  jatos.org's JSON Schema, which is not the check JATOS actually runs on import; the two can drift apart.

Cost: `studyInput`/`componentInput` in a `.jas` are "JSON text stuffed into a string", which is
unpleasant to edit by hand. Script toolsets generate them; people do not write them, so this is accepted.

**Adopting native exports (adopt; added after the 2026-12-14 evaluation)**: native tools almost never
keep identity. lab.js and jsPsych Builder mint new uuids on every export (the latter also puts a version
number in dirName and title); OSWeb keeps the study uuid but writes no component uuid; PsychoPy,
SurveyJS and PsyToolkit have no `.jas`; and all of them write studyInput as `null`. So the source
directory is the long-lived copy that guards identity and studyInput, and a native export is only
material fed into it: `build_jatos_study(adopt_from=…)` merges the export into the source.

| Taken from the export | Taken from the source |
|---|---|
| the whole assets directory; each component's `htmlFilePath`, `title`, componentInput (exporters put run parameters here, e.g. OSWeb) | the study's `uuid`, `title`, `dirName`, studyInput, `batchList` and every other property; each component's `uuid`, `active`, `reloadable`, `comments` |

Components pair by position. When the counts differ but the export's count equals the number of
**active** components in the source, they pair in order with the active ones (a JATOS export carries
components that earlier imports made inactive, which native exports know nothing about; local study 193
had 1 active + 3 inactive). Any other count mismatch is refused unless `component_map` is given (the
source index for each exported component; `null` = new component). When the source has no `.jas`, one is
created once (an export with a `.jas` gets its missing uuids filled in; one without uses `components` or
its only HTML file), and is fixed from then on. The merged result is checked in a staging area first and
replaces the source only with zero errors; the old `.jas` and assets stay in `<source>.adopt-backup/`.
`study_title` is used only at creation; `title` is not taken from the export, because jsPsych Builder's
title carries a version number, and the title is a basis of the content-size comparison for in-place
updates.

**Seeding from a JATOS export (seed_from; added after local testing)**: on the first adopt of a study
that is already online, the source does not have the online component uuids, and the uuids adopt
generates itself would make the next import add a component and make the online one inactive (tested on
local JATOS 3.11.2). So the first adopt can take `seed_from` = that study's JATOS export
(`export_jatos_study`, read-only `GET /studies/{id}`): the source is based on it (online uuid, component
uuids, studyInput, batches), and the native export is then merged in as in a normal adopt. A first adopt
without a seed gives a reminder in the response's `notes`.

When `dirName` differs from the name of the only directory, this is now a **warning**: JATOS import
renames the only directory to `dirName` (`ImportExportService.moveStudyAssetsDir`), which is exactly what
jsPsych Builder 4.4.0's export does (`experiment_0.1.0`/`experiment`). Packaging always writes under
`dirName/`.

A study can have only one deployer: OSWeb's "Publish to JATOS" and this toolset's deployment must not be
used alternately (the former overwrites studyInput and `endRedirectUrl` and replaces components). This is
a deployment rule, written in step 4.

## D2 (ruled, carried over) Identity is written in the source, not generated at packaging time

The `.jas`'s `data.uuid` and every component's `uuid` are required. If any is missing,
`check_jatos_study` reports an error and `import_jatos_study` refuses **before any network request**.

The reason carries over from `jatos-pipeline` "A generated experiment carries an explicit,
rebuild-stable study identity": an identity that exists only in the memory of one deployment differs on
the next deployment or another machine, and the overwrite gate never matches. A missing component uuid
is worse: every import creates a new component and makes the old one inactive, and later data from
participants in progress are refused with 403.

The only difference from the current state is where it is stored: `.osexp`'s `set jatos_uuid` →
`.jas`'s `data.uuid`. `opensesame-osweb-mcp` currently derives the component uuid from the study uuid
with `_derived_component_uuid(study_uuid)`; with several components the derivation is no longer unique,
so the uuids are written out.

## D3 (proposed) `check_jatos_study` has two levels, "error" and "warning"; wiring checks are warnings

| Level | Check | Why this level |
|---|---|---|
| error | exactly one `.jas`, parseable, passes the checks of JATOS's import code (version, title, `dirName`, `htmlFilePath` pattern, JSON inputs, worker types) | JATOS refuses it |
| error | exactly one top-level directory (JATOS refuses more than one); no symlinks in the assets | refused; packaging would pull in content from outside the source |
| error | the study and every component have a uuid, and component uuids are unique | D2 |
| error | every `htmlFilePath` exists inside `<dirName>/` and does not leave it | 404 once online; path traversal |
| error | `<dirName>` matches the actual directory name | JATOS names the assets directory after it |
| warning | a component's HTML does not load `jatos.js` | a builder may inject it at run time |
| warning | no call that sends results anywhere in the assets | static scanning cannot see through framework wrappers |
| warning | no call that ends or redirects anywhere in the assets | same as above |
| warning | resources loaded by absolute path or `http://` | breaks on another server; mixed content on HTTPS pages |

Wiring checks can only be warnings: lab.js, OSWeb and PsychoJS wrap the `jatos.*` calls in their own
libraries, so not finding them literally does not mean they are not wired. **A static warning is not a
run-time verification**: actually running it once and seeing whether data arrive is the "testing" job of
each script toolset (scope point 2).

**False-positive fix (2026-12-14, after the evaluation "Evaluate open design rulings against native
tools")**: the official documentation only gives a recommended wiring, no hard rules, and the official
examples themselves deviate in three ways, none of which may trigger a warning: loading `jatos.js` at
run time (PsychoPy example `jQuery.getScript("jatos.js")`; rule: any string literal in any asset that
points to `jatos.js`), calling through an alias (Ouvrai example `jatosApi = window.jatos`; rule: collect
`x = jatos`/`x = window.jatos` aliases first, then match calls), and JATOS's own absolute path
`/assets/javascripts/jatos.js` (OSWeb export; rule: any src ending in `jatos.js` counts as wired and is
not counted as an absolute path). After the fix, all remaining warnings on 27 official examples are real
portability issues (see `evidence-build-check.md`).

Calls scanned for (source: jatos.org "jatos.js Reference"): sending results `submitResultData`,
`appendResultData`, `uploadResultFile`, and the data-carrying `startNextComponent`, `startComponent*`,
`endStudy*`; ending `endStudy`, `endStudyAndRedirect`, `endStudyWithoutRedirect`, `startNextComponent`,
`startLastComponent`, `abortStudy*`.

## D4 (ruled, carried over) Deployment behaviour is moved unchanged

The gates and in-place update of `import_jatos_study` carry over the accepted behaviour of
`opensesame-osweb-mcp` point by point, **without redesign**:

- Deploy gate `JATOS_ALLOW_DEPLOY` (read at server start-up, opened only by a person).
- Overwrite gate: an explicit `overwrite_study_id` that must match the id of the study with the same uuid
  on the server.
- In-place update, and **the update itself** never DELETEs; `keepProperties`/`keepAssets` are not used.
  (The separate delete tools delete only a study or component with no results; see D13.)
- Online settings (`endRedirectUrl`, `studyEntryMsg`, component `reloadable`, etc.) are written into the
  `.jas` and applied by JATOS on import.
- Re-confirmation of content size `confirm_content_change`; a locked study is refused in pre-flight.
- URL normalisation, passing error bodies through, audit log, credentials never in any output.

Only two places need generalising:

1. **Pairing and keeping several components** (to verify): currently `_jatos_choose_component` picks
   only one component. With several components they must pair one by one by uuid; what JATOS does with
   online components that are not in the source (delete? make inactive?) has to be tested on a local
   JATOS before the specification can be written.
2. **Metrics of the content-size comparison**: currently "title, total cycle count, total pool size", the
   last two being OpenSesame concepts. Generalised to "title, number of components, total assets size".

## D5 (proposed, to verify) `build_id` goes in a reserved key of `studyInput`

Currently `set build_id "<12 characters>"` is injected into the OpenSesame script and recorded per row
by the logger. The problem it solves does not depend on the type: people who started before an update
run the old version and their data go into the same component; only this tells them apart.

Once generalised, this toolset **cannot** record per row for arbitrary scripts. What it can do:

- At packaging time compute `build_id` (a 12-character content hash of the assets + `.jas`) and write it
  into the reserved key `jatos_mcp_build_id` of `studyInput`; the script reads it as
  `jatos.studyInput.jatos_mcp_build_id`.
- `check_jatos_study` gives a **warning** when the key name is not found in the assets.
- **Writing it into every result is the responsibility of each script toolset**; this toolset only
  supplies the value and reports it.

(a) Decided (implemented): an empty string or `null` is treated as `{}`; an array or scalar makes
`build_jatos_study` **refuse** with an explanation, and it does not rewrite the study's input. Older
exports use the alias `jsonData`, and the key is written there; an empty alias present alongside is
removed (Jackson applies aliases in document order, and leaving it would overwrite the value with null).
The old `build_id` is stripped before `build_id` is computed, so unpacking a packaged `.jzip` and packing
it again leaves `build_id` and the SHA-256 unchanged.
(b) Confirmed (JATOS source `StudyService.updateStudyCommon`; tested on local JATOS 3.11.2, 2026-12-14):
an overwrite import replaces the whole online studyInput with the `.jas` value. So studyInput belongs to
the source and must be compared before import: `check_jatos_study_input` (sends only GET) lists the
differences between server and source (ignoring the reserved key; `null`/`""`/`{}` count as empty), and
`write_back=True` writes the server value back into the source; `import_jatos_study`'s pre-flight calls
it, and a difference needs explicit confirmation (tasks 6.6).

The reason not to use result metadata carries over from the earlier ruling: only FINISHED results have
the full context.

## D6 (ruled) The CLI does read-only and local commands first; deployment goes only through MCP

**The user agreed (2026-12-14).**

The MCP deploy gate is a hard gate because the environment variable is passed in by the host **at server
start-up**, out of the agent's reach. The CLI does not have this property: an agent with a shell can set
the variable on the same line and call it. Moving the same environment variable to the CLI gives a gate
that looks the same but that the agent can open itself.

Recommendation: the first CLI version provides only `build`, `check`, `status`, `studies`, `url`,
`batches` and `results` (discover and export), **not `import`**. If people want to deploy from the
command line, a confirmation the agent cannot open is designed separately (for example, requiring the
study title to be typed in an interactive terminal); that is not in this change.

## D7 (ruled, carried over) Batches, batch sessions and group sessions stay read-only

JATOS 1.1.0 can fully read and write batches and sessions over REST; providing no write tools is a policy,
not a limitation. After generalisation this matters more: conditional assignment (batch session) and
multi-player studies (group session) are **state that participants are reading and writing at run
time**, and a tool changing it from outside changes an experiment in progress.

This toolset packages, checks, deploys and retrieves data for `groupStudy: true` studies as usual; whether
a read-only group discovery (`GET /batches/{id}/groups`) is needed is left for a change when there is an
actual multi-player study.

## D8 (ruled) Licence: Apache-2.0

**Ruling (user, 2026-12-14): Apache-2.0, matching the JATOS parent repository.** The moved code is
relicensed by its copyright holder. The analysis before the ruling is kept below for the record.

- `opensesame-mcp/pyproject.toml`: `license = "GPL-3.0-or-later"`.
- This fork's `LICENSE`: Apache-2.0 (JATOS).

`jatos-mcp/` is a separate directory and does not link with JATOS, so it can have its own licence file.
Two possible paths:

| Approach | Condition | Consequence |
|---|---|---|
| `jatos-mcp/` uses GPL-3.0-or-later, with its own `LICENSE` in the directory | none | consistent with `opensesame-mcp`, code can move directly; a different licence from JATOS in the same repo, which the README must state |
| `jatos-mcp/` uses Apache-2.0 | the copyright holder of the moved code (you) agrees to relicense it as Apache-2.0 | consistent with JATOS; simpler if contributing upstream later |

The moved half does not import `libopensesame` (GPL), so both paths work technically; this is the
copyright holder's choice, not one I can make.

## D9 (proposed) Tests move with the code, and behaviour is locked by tests

The tests in `opensesame-mcp/tests/` that cover the JATOS client are copied with the code; first they
must all pass in the new package, then generalisation starts. The order is fixed as "move as is → tests
green → generalise", so that moving and changing behaviour are never mixed in one commit where they
cannot be told apart.

New modules import both ways, "package-relative import + absolute import under `except ImportError`"
(`opensesame-osweb-mcp` BUG-019: when the server is started as a script, `__package__` is empty).
`pyproject.toml` stays all ASCII.

## D10 (ruled) Deployment accepts only converted sources; a new uuid with the same title needs confirmation

**User's ruling (2026-12-14): before import, confirm that the script to import has been converted.**

"Converted" becomes three checks in the tool; the first two send no request:

1. The input must be a **directory**. A `.jzip` or other file is always refused, because native exports
   exist as files.
2. The directory must pass `check_jatos_study` (zero errors). OSWeb's native export has no component
   uuid and is stopped here.
3. Unpacked native exports from lab.js and jsPsych Builder **do pass** the first two (they carry complete
   uuids that change every time). The signal that identifies them is on the server: the uuid matches no
   study, but the title already exists. This is refused unless `confirm_new_study=True`.

Check 3 cannot stop "a re-export whose title also changed"; that case creates a new study, the same as
the native tool's own behaviour, so nothing gets worse. No "converted" marker file is written in the
source directory: a marker can be copied, and whether an identity is stable can only be known against
the server.

## D11 (ruled) Components and study input on in-place update

- Components pair by uuid; "exactly one active component" is no longer required. **Deactivating an online
  active component** falls under `confirm_content_change` (later data from participants in progress sent
  to that component would be refused); adding a component needs no confirmation.
- `studyInput` is removed from the "keep online settings" list: it belongs to the source (D5). When server
  and source differ, `confirm_study_input_change=True` is required, or first write it back to the source
  with `check_jatos_study_input(write_back=True)`.
- Kept values are written into the **packaged** `.jas` (`build_source(jas_overrides=…)`) and applied after
  build_id is computed: build_id is determined by the source alone and does not change with the settings
  on the target server; the source files are not modified by the import.
- The size metrics become three type-agnostic ones (title, number of active components, total assets
  size, the last read from `GET /studies/{id}/assets/structure?flatten=true`); when the online
  `jatos_mcp_build_id` equals the local one they count as the same and are not compared.

## D12 Identity comparison: both directions merged into one report (2026-12-15, adopted by csc's ruling)

Source: cross-reference of local acceptance (46 official examples) and the evaluation "D1/D3/D5 compared
with native tools".

JATOS treats the three kinds of uuid inconsistently on import (`ImportExportService`, data model): the
same study uuid = the same study, overwritten directly; a component uuid belonging to another study = 403
after upload (`checkForExistingComponents`); for a duplicate batch uuid JATOS does no prior check, and a
fresh import hits the database unique index `BATCH(UUID)` and returns 500; the transaction is rolled back,
but the assets directory already moved in stays on the server's disk as an orphan (the unique constraint
is not visible in the entity model; it was only found by testing). Native exporters have the opposite
problem (the same study changes uuid on every export, D1). Together they give four combinations:

| | Same uuid exists on the server | It does not |
|---|---|---|
| Actually the same study | `update`: in-place update | `new_same_title`: native re-export; use adopt + `seed_from` instead |
| Actually a different study | `update_title_differs` or component/batch collision: new identity | `new`: fresh import |

- **A2** `check_jatos_study_identity` (read-only, sends only GET, requests no code) reports the
  combination, collisions, studies with the same title, and whether the assets directory name is already
  in use; when the study is online it also reports the lock state, the result count of each online
  component with a suggested action, and deployer signals. The logic is in `identity.py` (pure
  functions), and the import pre-flight uses the same code. Only studies visible to the token's user are
  compared.
- **A1** `import_jatos_study` refuses before upload: a component uuid belonging to another study (in any
  case); a batch uuid belonging to another study (fresh import only; in-place update does not touch online
  batches). An overwrite with a different title points out in the refusal message that the uuid may be
  shared.
- **A3** `build_jatos_study(new_identity=True)`: replaces all study, component and batch uuids in the
  source `.jas` and **writes them back to the source** (the old `.jas` stays in
  `<source>.identity-backup/`). This extends adopt's existing rule "generate once when uuids are missing
  and write back to the source"; it is not an exception to D2: uuids are still generated only on explicit
  request, fixed once generated, and never written only into the produced jzip. It can be combined with
  `adopt_from` for a first adopt; it cannot be combined with `seed_from` (the purpose of a seed is to keep
  the online identity).
- **G** Deployer signals: when the online study input has no `jatos_mcp_build_id`, or there are active
  online components the source does not have, the report and the import messages say "the last deployment
  may not have come from this tool". This is a hint, not a gate (before the first deployment by this tool
  there is no build id anyway).
- **H** When the target server URL has a path prefix (`jatos.urlBasePath`) and the assets load the
  library from `/assets/javascripts/jatos.js`, refuse before any network request (recommended in the D3
  evaluation, not implemented before).
- **B/E/F** On adopt: archive entries whose names start with `/` are treated as relative paths (JATOS
  itself refuses them with 400; `..` and drive letters are still refused); object-form study/component
  inputs are converted to equivalent JSON text (then handled as in D5); generic assets directory names get
  a hint. The import response carries `online_dir_name` (JATOS adds a suffix automatically when the name
  is in use).
- **C** `list_jatos_studies` carries `locked`.

Tested on local JATOS 3.11.2 (2026-12-15, importing directly, bypassing the tool): component uuid
collision → 403, clear message, nothing left behind; batch uuid collision alone → 500 (unique index
23505), transaction rolled back, but an orphan assets directory
`study_assets_root/dot-density-metacognition_2` is left; a failed import with `/` paths also leaves
`JatosImport_*` temporary directories. So refusing batch uuids in advance is necessary: only when the tool
stops it before upload is nothing left on the server.

## D13 Deletion principle: only delete a study or component that has no results (2026-12-15, csc's ruling)

The principle changes from "never DELETE" to "delete only a study or component that has no results".
Updates are still in-place updates, never delete-then-import.

- Tools `delete_jatos_study` and `delete_jatos_component` (`delete` added to the verb list). The CLI has
  no delete command (same reason as D6).
- A separate capability gate opened by a person, `JATOS_ALLOW_DELETE`; it and `JATOS_ALLOW_DEPLOY` do not
  substitute for each other; the agent must not open it itself.
- An explicit target that must corroborate itself: a study needs `study_id` + `study_uuid`; a component
  needs `study_id` + `component_id` + `component_uuid`.
- "No results" is read from the server just before the DELETE: study = zero study results (any state, any
  batch); component = zero component results. **If it cannot be read or understood, refuse** (fail
  closed).
- A locked study (and its components) is refused; an active component also needs `confirm_active=True`.
- Every deletion and refusal is audit-logged; after deleting, read back to confirm it no longer exists.
- Known limit: a participant who starts between the count check and the DELETE is not seen, so do not
  delete a study whose links are still circulating.
- Batches and batch sessions still have no write or delete tools (D7 unchanged).

## The `mcp-interface` delta (task 3.6)

The requirements in `specs/mcp-interface/spec.md` are the script-type-agnostic part of the `mcp-interface` specification of
`opensesame-osweb-mcp`, restated for this toolset's tool names (task 3.6). Each one ends with a **Source**
line naming the requirement it was carried over from, and says where this toolset deliberately differs.
Requirements of that specification that concern OpenSesame authoring (planning form, mapping table,
experiment build, `.osexp` saving, inline templates, stage guide) are not carried over: they belong to the
per-type toolset. Deployment behaviour that `jatos-study` already states (in-place update, component pairing,
study input, large content change, locked study) is not repeated here.

Sources, requirement by requirement (names on the right are requirements of `opensesame-osweb-mcp`'s
`mcp-interface`):

| Requirement here | Source | Where this toolset differs |
|---|---|---|
| Tool names are verb_noun from an allowed verb set | `mcp-interface` "Tool naming is verb_noun from the allowed verb set" | `delete` was added for `delete_jatos_study` and `delete_jatos_component` (owner's ruling, 2026-12-15; design D13). |
| A successful call returns one structured object | `mcp-interface` "Success response shape" | that requirement words the shape as `{content:[{type:"text",text}], data:{}}`. The JATOS tools carried over from `opensesame-osweb-mcp` return a flat object, and the tools added here follow them; this requirement records the shape as it is. |
| A tool handler never throws | `mcp-interface` "Error response shape — never throw" | none |
| Every tool that talks to JATOS returns the JATOS fields | `mcp-interface` "JATOS tool response fields" and "JATOS results tools carry the JATOS response fields" | stated for tools that act on one study; `list_jatos_studies` returns a bare list, as it does in `opensesame-osweb-mcp` (carried over unchanged) |
| A side effect is gated by a precondition inside the handler | `mcp-interface` "Side-effecting tools are gated by deterministic server-side preconditions" | the separate deletion capability is this toolset's (design D13). |
| The absence of an endpoint is never a gate | `mcp-interface` "The absence of an endpoint is never a gate" | none |
| Batch and session writes are excluded by policy | `mcp-interface` "Batch mutation is excluded by policy, not by the API surface" | See also `jatos-study` "Batch, batch-session and group-session state is read-only". |
| A token need not enter the conversation and never reaches any output | `mcp-interface` "Credentials are runtime-supplied and never agent-readable" and "A resolved credential never reaches any output" | in `opensesame-osweb-mcp` only read-only tools resolve a credential. Here `import_jatos_study` and the delete tools resolve one as well (owner's ruling, 2026-12-15), always after their capability gate, which a resolved credential never replaces. |
| Credential failures are distinguishable | `mcp-interface` "Credential resolution failures are distinguishable" | none |
| Token validity is not inferred from an administrator-only endpoint | `mcp-interface` "JATOS REST quirks honored at the pinned API version" | none |
| An overwrite or a delete requires an explicit target | `mcp-interface` "Deletes require an explicit, non-inferred target" and "Study deletion uses the plural studies endpoint" | this toolset has delete tools, limited to a study or component with no results (`jatos-study` "Only a study or component without results can be deleted"). |
| Remote state-changing calls are audit-logged | `mcp-interface` "Remote state-changing calls are audit-logged" and "An authorized in-place update is audit-logged with what it kept" | the record also carries `credential_from` (argument, file, env or none) and the delete tools' events. |
| A participant link is a study-code link for the batch described | `mcp-interface` "Participant run_url is a study-code link" | none |
| Reading does not request a study code, and a deliberate null says so | `mcp-interface` "Batches and their active worker types are discoverable" and "A deliberately absent run_url says so" | here the rule also covers `list_jatos_results` and `export_jatos_results`, which take `with_run_url` (default false). |
| Batches and their active worker types are discoverable | `mcp-interface` "Batches and their active worker types are discoverable" | none |
| Result selectors are sent singly and checked by the tool | `mcp-interface` "JATOS result selectors are unioned, not intersected" | none |
| The running server's build is inspectable | `mcp-interface` "The running server's build is inspectable" | none |
| The server works under the launch method its configuration uses | `mcp-interface` "The server runs under the launch method its own configuration uses" | none |
| Read-only context is a resource, and a workflow is a prompt | `mcp-interface` "Read-only context is exposed as Resources", "Resource URIs use a documented scheme and mime type", "Guided workflows are exposed as Prompts", "A results-download workflow is exposed as a Prompt" | none |
| Loopback spellings name the same server | `mcp-interface` "Credential resolution failures are distinguishable" | none |

The reasons for the `jatos-study` requirements are in `rationale.md`. Requirement text is kept under
500 characters so that `openspec validate --strict` passes (task 1.3).
