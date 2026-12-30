# Tasks — add-jatos-properties-read

> English translation of
> [`openspec/changes/archive/2026-12-30-add-jatos-properties-read/tasks.md`](../../openspec/changes/archive/2026-12-30-add-jatos-properties-read/tasks.md).
> The original is authoritative; if the two differ, follow the original.

## 1. Spec
- [x] 1.1 `jatos-study` ADDED: full properties read-only, no study code, members as a count, input fields parsed
- [x] 1.2 `openspec validate add-jatos-properties-read --strict` passes

## 2. Implementation
- [x] 2.1 `properties.py`: normalise the JATOS response (study / component / batch fields, input parsing, the `jsonData` alias, member count)
- [x] 2.2 `get_jatos_study_properties` (read-only, a single GET; JATOS required fields; `run_url: null`)
- [x] 2.3 `list_jatos_batches` gains fields (existing fields unchanged)
- [x] 2.4 `jatos-cli properties`
- [x] 2.5 Unit tests (fake server); CI tool count 16

## 3. Documentation
- [x] 3.1 README and manual, Chinese and English

## 4. Real-server tests (csc's computer)
- [x] 4.1 Local JATOS 3.11.3 (9000): response shape for several components, several batches and a group study matches the schema
  - 2026-12-15: the same two official examples imported as new studies, then read. apiVersion 1.1.0, top-level
    fields the same as on cortex, GET only, no member names. lab.js Flanker (builder export packaged by
    jatos-mcp, new identity) also passed on both servers.
  - Follow-up: official group_and_batch_test (groupStudy, 2 components) with a new identity, plus a second batch
    added to the source, imported as a new study on both servers. Component order, both batches' limits /
    worker types / comments / `batch_input`, `groupSessionWriteScope` (MEMBER), `study_input` and member_count
    all correct, GET only. JATOS re-spaces inputs: compare `value`, not `raw`. Not covered: `componentInput`
    with content (unit tests only).
- [x] 4.2 cortex: `apiVersion`, `withBatchProperties` takes effect, field names, actual content of `members`, GET only (the study csc names)
  - 2026-12-15: official examples OSWeb lexical-decision and jsPsych 7 simple RT each imported as a new study,
    then read. apiVersion 1.1.0; each properties read sends 2 GETs; keys are `components` / `batches` /
    `studyInput` / `componentInput` / `batchInput`; `members` is `{id, username}`, the output has only the count;
    batches match `list_jatos_batches`. The response also has `groupSessionWriteScope` (now in the output) and
    `descriptionHash` (internal value, not output).
  - Finding: an official example's uuid may already belong to someone else's study on the server; the identity
    check cannot see it, and JATOS returns 403. The `import_jatos_study` result for a 403 now carries a `hint`
    pointing to `build_jatos_study(new_identity=True)`.
- [x] 4.3 Live studies collecting data on another public JATOS server (2 studies, read-only; no import, no study code, no results read)
  - 2026-12-15: 1 component each (`componentInput` with content, parsed), 7 and 8 batches (order, fields and
    `batch_input` parsing consistent with `list_jatos_batches`), GET only, members as a count. This covers what
    4.1 left out: `componentInput` with content and many batches on real data.
