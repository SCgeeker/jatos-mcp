# add-jatos-properties-read — read-only tool: full properties of a study, its components and batches

> English translation of
> [`openspec/changes/archive/2026-12-30-add-jatos-properties-read/proposal.md`](../../openspec/changes/archive/2026-12-30-add-jatos-properties-read/proposal.md).
> The original is authoritative; if the two differ, follow the original.

## Why

Existing tools all read `GET /studies/{id}/properties`, but each picks out only the few fields it needs; no tool
gives the user the full properties. The six online settings deliberately kept on import (`endRedirectUrl`,
`studyEntryMsg`, comments, linearStudy, allowPreview, groupStudy), the batches' member limits and batchInput, and
the components' reloadable and componentInput cannot be seen today. Editing these properties is still done by a
person in the JATOS web interface (recorded as a tool limitation), so people and agents should at least be able
to see their values.

## Rulings (csc, 2026-12-15, the four recommendations of the development plan)

1. Study members are returned as a count only, never as user names (JATOS user names are often e-mail addresses).
2. The first version does not compare with a local source; comparing all properties with `source_dir` is left
   for a second version.
3. No separate MCP resource.
4. Real-server tests may use cortex, with read-only calls only, limited to the study csc names; they run on csc's
   computer (the cloud environment cannot reach cortex).

## What Changes

- New tool `get_jatos_study_properties(url, token, study_uuid_or_id)`: one
  `GET /studies/{id}/properties?withComponentProperties=true&withBatchProperties=true`, returning the full
  properties of the study, every component and every batch, plus the JATOS required fields; `run_url` is always
  `null` (no study code is fetched).
- `list_jatos_batches` additionally returns, per batch, the member limits, comments, batchInput and uuid; existing
  fields are unchanged.
- New command `jatos-cli properties <study>`.
- Tool count 15 → 16.

## Not in this change

- Any write (`PATCH /studies/{id}/properties`, `PATCH /batches/{id}`, creating or deleting a batch): design D7
  and the known limits are unchanged.
- Reading batch sessions and group sessions.
- Comparison with a local source (second version).

## Impact

- Specification: new requirements in `jatos-study` (see `specs/jatos-study/spec.md`).
- Code: `server.py` (shared read function, new tool, `list_jatos_batches` fields), new module `properties.py`
  (pure functions), `cli.py`.
- Documentation: README and manual in both languages; the tool-count check in CI.
