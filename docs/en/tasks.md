# Tasks — add-jatos-study-toolset

> English translation of
> [`openspec/changes/add-jatos-study-toolset/tasks.md`](../../openspec/changes/add-jatos-study-toolset/tasks.md).
> The original is authoritative; if the two differ, follow the original.

> Scope: packaging, checking, deployment, results retrieval. **Not** script generation or testing (each
> script toolset is responsible for those).
> ⚠️ This change **must not** modify JATOS itself (`app/`, `modules/`, `conf/`, `build.sbt`), and
> **must not** modify `opensesame-osweb-mcp`.
> ⚠️ The deploy gate can only be opened by a person. The agent must not set `JATOS_ALLOW_DEPLOY` or
> change `.mcp.json`.

## 0. Rulings (before starting)
- [x] 0.1 Scope: only packaging, checking, deployment, results retrieval (user, 2026-12-14)
- [x] 0.2 Location: a new branch of the fork `SCgeeker/JATOS-MCP-dev` (user, 2026-12-14)
- [x] 0.3 Licence: **Apache-2.0**, matching the JATOS parent repository (user, 2026-12-14; design D8)
- [x] 0.4 The first CLI version **has no** deploy command (user agreed, 2026-12-14; design D6)
- [x] 0.5 Confirm design D1 (`.jas` as the hand-over interface), D3 (wiring checks are warnings) and D5
      (`build_id` in `studyInput`): all three keep their original direction, each with one correction
      (adopt, detection rules, study input belongs to the source); the user adopted them when agreeing to
      merge PR #1/#2 and step 4 on 2026-12-14, and they were verified on a local JATOS (conclusions in
      design D1, D3, D5)

## 1. Spec (before code)
- [x] 1.1 `jatos-study` ADDED: definition of the study source directory, identity, packaging, checking,
      division of work (this change's delta)
- [x] 1.2 Revise the delta according to the rulings in §0 (adopt, study input, converted source, uuid
      pairing, result files, CLI, identity comparison and deletion are all written in)
- [x] 1.3 `openspec validate add-jatos-study-toolset --strict` passes
  (2026-12-15, openspec CLI 2.4.1: `Change 'add-jatos-study-toolset' is valid`. To get there, each
  requirement's text was brought under 500 characters: over-long `jatos-study` entries were split
  (20 became 37, all existing scenarios kept, 3 added), reasons and evidence moved to `rationale.md`;
  the `mcp-interface` source mapping moved to a table in design.md.)

## 2. Skeleton
- [x] 2.1 `jatos-mcp/pyproject.toml` (all ASCII; Python 3.13; `mcp[cli]<2`, `httpx`; no `opensesame-*`)
      `mcp` is pinned to 1.x: 2.x renames `FastMCP` to `MCPServer`, and the moved code uses the 1.x API.
      Upgrading is a separate change.
- [x] 2.2 `src/jatos_mcp/server.py` starts on stdio and also imports **when launched as a script**
      (`test_script_launch.py`)
- [x] 2.3 `jatos-mcp/LICENSE` (Apache-2.0)
- [x] 2.4 Confirm the fork's `.gitignore` does not swallow files needed in `jatos-mcp/` (it ignores
      names such as `target`, `logs`)

## 3. Move the JATOS client as is (design D9: move, tests green, then generalise)
- [x] 3.1 Credential resolution (`_credentials.py`) and its tests
- [x] 3.2 URL normalisation, passing error bodies through, audit log (`_jatos_base`, `_jatos_http_error`,
      `_jatos_exc_text`, `_audit`)
- [x] 3.3 `get_jatos_status`, `list_jatos_studies`
- [x] 3.4 `get_jatos_study_url`, `list_jatos_batches` (study code; batches read-only)
- [x] 3.5 `list_jatos_results`, `export_jatos_results`
- [x] 3.6 Move the type-agnostic requirements of `mcp-interface` one by one into this directory's
      `specs/`, each marked with its source
  (2026-12-15: `specs/mcp-interface/spec.md` has 20 requirements; sources and differences are listed one
  by one in the table in design.md: the verb list adds `delete`, success responses are a flat object,
  import and delete tools may also resolve credentials, read-only tools do not request a study code by
  default. Not moved: the OpenSesame authoring requirements (planning form, mapping,
  build_experiment_from_form, `.osexp` saving, inline template, stage guide); deployment behaviour already
  stated by `jatos-study` is not repeated. The content is rules only, with no hostnames or data.)
- [x] 3.7 The moved tests all pass in the new package: **78 passed, 4 skipped** (baseline, 2026-12-14;
      after synthetic fixtures were added the 4 skips pass).
      The 4 skips needed `jatos_results_drm.zip` (a results file captured from a real server, kept in the
      private source repo and not put in this public fork); the 25 tests that call `jatos_import_study`
      were deferred to §6, listed in `tests/PORTING.md`.
- [x] 3.8 Tools renamed to `<verb>_<noun>`: `get_jatos_status`, `list_jatos_studies`,
      `get_jatos_study_url`; audit log changed to `JATOS_MCP_AUDIT_LOG`/`~/.jatos-mcp/audit.jsonl`
      (committed separately from the move)

## 4. `build_jatos_study`
- [x] 4.1 Source directory → `.jzip`; packaging the same input twice gives identical bytes
      (`src/jatos_mcp/build.py`)
- [x] 4.2 Write `build_id` (as proposed in design D5; 0.5 still to be confirmed)
- [x] 4.3 Round trip: unpack `potato_compass.jzip` → pack → unpack again; `.jas` and assets content
      identical
- [x] 4.4 Round trip of official examples. The official jsPsych Go/NoGo no longer exists; jsPsych 7
  Simple Reaction Time is used instead. Committed: Hello World, jsPsych 7, SurveyJS, 2048, Drawing
  (2 components + uploaded files), Group Chat (group study). JATOS_examples is Apache-2.0
  (`tests/fixtures/examples/README.md`). All 27 examples were also run via `JATOS_EXAMPLES_DIR`: all pass

- [x] 4.5 Adopt native exports (design D1 adopt): `build_jatos_study(adopt_from=…)`; identity,
  studyInput and batchList are held by the source; components pair by position, a count mismatch needs
  `component_map`; a `.jas` is created once when absent (`tests/test_adopt.py`)
- [x] 4.5b Feedback from local testing: the first adopt can `seed_from` the online study's JATOS export
  (new read-only `export_jatos_study`); a single directory name different from `dirName` becomes a
  warning, and packaging writes under `dirName/` (`tests/test_seed_and_study_input.py`)
- [x] 4.5c Adoption reports an export whose study uuid differs from the source's (`adopt.study_uuid_differs`
  and a note) and does not refuse it: lab.js and jsPsych Builder write a new uuid on every export (agreed by
  csc, 2026-12-28; unit tests, no server touched)
- [x] 4.6 Accept adopt with real native exports: tested on local JATOS 3.11.2 (127.0.0.1:9000),
  2026-12-14, artifacts not put in the public repo: OSWeb (study 193, seed_from + in-place update,
  components 4→4), jsPsych Builder 4.4.0 (`DIRNAME_MISMATCH` is a warning, packaged under
  `experiment_0.1.0/`), lab.js builder (the user's own export, study 206): check zero errors, adopt keeps
  identity, import and overwrite keep id/uuid/components, packaging bytes reproducible. Re-importing the
  native file directly also overwrites in place, but studyInput is cleared to null (evidence for D5).
  - [x] 4.6a A second lab.js builder export of the same study: same assets, but study/component/batch
    uuids all new (confirmed by testing). Adopted into the existing source and overwritten, it is still
    study 206 (1 component); importing the native file directly becomes new study 207, and JATOS renames
    dirName to `study_2`.

## 5. `check_jatos_study`
- [x] 5.1 Each error-level check (design D3), one broken fixture each (`tests/test_check.py`)
- [x] 5.2 Each warning-level check, one fixture each; official examples have **zero errors**
- [x] 5.3 The warnings each official example triggers are in `evidence-build-check.md`

## 6. `import_jatos_study` (generalised)
- [x] 6.1 Input becomes a study source directory; gate order and refusal messages carried over
      (`import_jatos_study`, `tests/test_import_jatos_study.py`, 47 cases)
- [x] 6.1b **Converted gate** (user's ruling, 2026-12-14): a file or a source with check errors is always
      refused before any request, with an explanation of how to adopt it; when the server has no such uuid
      but has a study with the same title, refuse unless `confirm_new_study=True`
- [x] 6.2 On in-place update of a multi-component study, online components no longer in the source
      become inactive, their results are kept, and they can be revived with the original uuid
      (tested with real data on local 3.11.2, 2026-12-14)
- [x] 6.3 Specification and implementation: pair by uuid (matched/added/deactivated); online settings of
      every kept component are preserved; deactivating an online active component needs
      `confirm_content_change=True`
- [x] 6.4 Content-size comparison becomes "title, number of active components, total assets size"; not
      compared when the online build_id equals the local one
- [x] 6.5 After in-place update the online `studyInput` is replaced wholesale by the `.jas` value
      (source code + local 3.11.2 test; design D5 (b))
- [x] 6.6a `check_jatos_study_input`: compare server and source studyInput before import; can
      `write_back` (sends only GET)
- [x] 6.6b `import_jatos_study`'s pre-flight compares study input; a difference needs
      `confirm_study_input_change=True`; study input is no longer in "keep online settings" (it belongs to
      the source)
- [x] 6.7 The 25 deferred deployment tests from opensesame-mcp: their behaviour is covered by the new tests
      of 6.1, mapped one by one in `tests/PORTING.md` "Deferred tests: how they were covered"; the
      OSWeb-specific ones (orig.osexp comparison, cycle count, `osexp://` resource) are not moved.
      One behaviour is reversed by the 2026-12-15 ruling: import now resolves credentials (noted in the
      table)

## 7. Extending results retrieval
- [x] 7.1 Result data assumes no format: `export_jatos_result_files` writes each component result's
      data.txt as is, with metadata.json and an index
- [x] 7.2 Uploaded files: retrieved together. The implementation uses `POST /jatos/api/v1/results`
      (data + files + metadata in one archive) rather than a separate `/results/files` call, because the
      index needs the metadata to name the component
- [x] 7.3 Each index row names the component id/uuid/title (`index.json`, `index.csv`).
      The CSV columns of `export_jatos_results` are unchanged (another real-archive test depends on their
      order)

## 8. CLI (per 0.4)
- [x] 8.1 `src/jatos_mcp/cli.py`: `check`, `build`, `status`, `studies`, `url`, `batches`, `results`,
      `export-results`, `export-files`, `export-study`, `check-input`; **no deploy command** (locked by a
      test)
- [x] 8.2 CLI and MCP share one set of functions, not two copies
- [x] 8.3 `results`/`export-results` do not request a study code by default (requesting one creates a
      StudyLink); only with `--with-run-url`

## 8b. Handling conflicts found in acceptance (design D12, D13; all adopted by csc's ruling, 2026-12-15)
- [x] 8b.1 `identity.py`: `identity_report` (four combinations, collisions, same title, directory name),
      `online_component_report`, `deployer_signal`
- [x] 8b.2 `check_jatos_study_identity` (read-only); CLI `check-identity`
- [x] 8b.3 `import_jatos_study` pre-flight: refuse component/batch uuid collisions, title-difference and
      deployer hints, `online_dir_name`
- [x] 8b.4 `build_jatos_study(new_identity=True)` (including first adopt); CLI `build --new-identity`
- [x] 8b.5 URL path prefix + `/assets/javascripts/jatos.js` refused before import
- [x] 8b.6 Adopt: archive paths starting with `/`, object-form inputs, hints for generic directory names;
      `list_jatos_studies` carries `locked`
- [x] 8b.7 `delete_jatos_study`, `delete_jatos_component`: `JATOS_ALLOW_DELETE` gate, zero results, fail
      closed, audit
- [x] 8b.8 Deletion tested on local JATOS 3.11.2 (2026-12-15, c356d71; `JATOS_ALLOW_DELETE` opened by a
      person): all 5 cases that must not delete (has results, locked, id and uuid mismatch) refused with
      zero writes; only components 302, 303 and study 229 deleted; results 65/66 unchanged before and
      after; audit log correct, token masked.
      A direct import bypassing the tool also confirmed: component uuid collision → 403, nothing left
      behind; batch uuid collision → 500 and an orphan assets directory left behind.
- [x] 8b.9 Identity check and adopt tested on local JATOS 3.11.2 (2026-12-15, 174b489): four `/`-path
      examples adopt with zero errors, uuids kept.
      `check_jatos_study_identity` for Dot Density vs study 232: as is → `update_title_differs` (suggests a
      new identity); only study uuid changed → component and batch collisions; study and component changed
      → batch collision; `new_identity=True` → no collision.
      `import_jatos_study` refuses both colliding sources in pre-flight with zero writes; 232 unchanged.
- [x] 8b.10 A real import after `new_identity=True` (local JATOS 3.11.2, 2026-12-15, after c356d71): the
      Dot Density example gets new study/component/batch uuids, colliding with neither 232 nor 256,
      dirName unchanged; `check_jatos_study_identity` → `new_same_title`, zero collisions; an unconfirmed
      import is refused by the same-title gate (pointing to 256) with zero writes;
      `confirm_new_study=True` → new study 258, a single `POST /study`, `online_dir_name` is
      `dot-density-metacognition_3` (renamed automatically by JATOS; `_2` is the orphan left by the earlier
      500). In-place update with `overwrite_study_id=258`: uuids and components unchanged, nothing added or
      deactivated, directory name stays `_3`. 232 and 256 the same before and after.
- [x] 8b.11 Verifying the path-prefix check on a real JATOS
  - [x] Preconditions and read-only tools (2026-12-15, a throwaway JATOS 3.11.2 set up in the cloud
        container, `jatos.urlBasePath = "/lab/"`, stopped after use, containing no data):
        `/assets/javascripts/jatos.js` returns 404 and `/lab/assets/javascripts/jatos.js` returns 200, so
        the absolute path really cannot load the library on a prefixed server. With
        `http://127.0.0.1:9100/lab` as url, `get_jatos_status`, `list_jatos_studies` and
        `check_jatos_study_identity` all work (requests go to `/lab/jatos/api/v1/...`).
  - [x] Testing with the deploy gate open (2026-12-15, csc's machine, a separate JATOS 3.11.3,
        `urlBasePath` `/lab/`, fresh database, 9000 untouched; jatos-mcp 2909230; run and reported by the
        local verification thread):
        (A) two pages load `/assets/javascripts/jatos.js`: `import_jatos_study` refuses before any request,
        lists both files, audit reason `url-base-path`, token masked, 0 studies on the server.
        (B) switched to the relative path `jatos.js`: imported as study 1 (2 components), the study-code
        link contains `/lab/`, csc actually took part, and the results were retrieved correctly with
        list/export/result files.
        (C) in-place update with `overwrite_study_id=1`: id, uuid, components and links unchanged, assets
        and studyInput updated, the second participation recorded under the new build_id.
        Finding: a page in an assets subfolder that writes `../jatos.js` gets 404 (components are always
        served from `/publix/<srid>/<cuuid>/start`), and `check_jatos_study` did not warn about it; with
        csc's agreement the warning `JATOS_JS_PARENT_PATH` was added (2026-12-15).

## 9. Acceptance (needs a person to open the deploy gate, local JATOS)
- [x] 9.1 Official examples: `check` zero errors → `build` → `import` (fresh). Covered by the 42 examples
      of 9.5 (local JATOS 3.11.2); every response carries a study-code link. "The link opens in a browser
      and can be completed" is merged into 9.3
- [x] 9.2 `import` again (in-place update): study id, uuid and components unchanged (9.5, 42 examples);
      existing results unchanged was also confirmed with real data (results 65/66, identical sha256)
- [x] 9.3 Take part once by hand, then retrieve that data with `export_jatos_results`
  (2026-12-15, local JATOS 3.11.2, 12b6b09, run with read-only tools by the local verification thread and
  reported: after a manual run of the Snake Game example (group study, not OSWeb), `list_jatos_results`
  has 3 entries, all FINISHED, matching JATOS metadata; `export_jatos_result_files` retrieves 1 data.txt,
  and the other two component results without data are listed in `component_results_without_content`;
  `export_jatos_results` gives 1 row of 98 columns, `unparsed_lines` 0, and an independent re-parse
  agrees; batch, group and batch session are readable. Not done: a multi-player group run with two
  browsers going through all components at once.)
- [x] 9.4 Update the status and usage in `jatos-mcp/README.md`
- [x] 9.5 The generalised `import_jatos_study` was tested on local JATOS 3.11.2 (2026-12-15, 28bc9e7): of
      the 46 official examples on jatos.org, 42 succeed in fresh import and in-place update; 4 zips whose
      `.jas` path starts with `/` are refused by adopt, consistent with JATOS (HTTP 400).
      A locked study is refused with zero writes; an omitted token can be resolved from credential
      sources.
      Note: upstream examples can share study/component/batch uuids (Dot Density and Binocular Rivalry);
      a fresh import of the second one is treated as the same study and triggers the overwrite gate. That
      is a problem of the examples themselves, not a false alarm of the gate.
