# Project context — jatos-mcp

> English translation of [`openspec/project.md`](../../openspec/project.md). The original is
> authoritative; if the two differ, follow the original.

## Purpose

JATOS's only technical requirement for a study is that each component is an HTML page that loads
`jatos.js`. Interactive surveys, behavioural experiments and games can therefore all collect data on
the same JATOS server (see the project survey "Data-collection scripts supported by JATOS and a draft
plan for an AI-client toolset", 2026-12-14).

This toolset is **the layer that does not depend on the script type**: packaging, checking,
deployment and results retrieval.

## Division of work (owner's ruling, 2026-12-14)

```
 Per-type script toolsets (generate + test)      This toolset (type-agnostic)
┌────────────────────────────┐
│ opensesame-osweb-mcp       │──┐
├────────────────────────────┤  │  study source dir    ┌──────────────────────┐      ┌───────┐
│ (future) jsPsych toolset   │──┼───────────────────▶│ jatos-mcp            │─────▶│ JATOS │
├────────────────────────────┤  │  = one .jas          │ build/check/deploy/  │◀─────│       │
│ (future) survey, games     │──┘    + one assets dir  │ retrieve             │      └───────┘
└────────────────────────────┘                        └──────────────────────┘
```

- The hand-over interface is the **study source directory** (defined in `specs/jatos-study`), not a
  Python API.
- The existing JATOS tools in `opensesame-osweb-mcp` are this toolset's **starting point**: they are
  copied here and generalised, and both live side by side. When `opensesame-osweb-mcp` switches to
  calling this toolset is decided in a separate change.

## Version targets

| Component | Version | Source |
|---|---|---|
| JATOS | 3.11.x (checked against 3.11.3) | `VERSION` of JATOS `v3.11.3` |
| JATOS REST API | v1.1.0 | `jatos-api.yaml` |
| JAS (study properties file) schema | `"version": "3"` | jatos.org "JATOS Study Archive (JZIP)" |
| Python | 3.10 or later (managed by uv; CI tests 3.10 and 3.13 on Windows and Linux) | the floor of `mcp` 1.x |

`apiVersion` is not a build identifier: servers that both report 1.1.0 can still have different route
sets, so a new server must be tested in practice.

## Conventions carried over (source: `opensesame-osweb-mcp/openspec/specs/mcp-interface`)

- Tools are named `<verb>_<noun>`; verbs are limited to `open`, `list`, `get`, `set`, `save`, `build`,
  `run`, `check`, `import`, `export`, `delete`. `delete` was added on 2026-12-15 by the owner's ruling
  and is used only for "a study or component that has no results" (design D13).
- A success response is a flat JSON object (`ok: true` plus result fields; a result that fits in one
  sentence goes in `summary`); an error response is `{isError:true, content:[…]}`, and handlers do not
  throw.
- Responses of JATOS tools must include `ok`, `study_id`, `study_uuid`, `run_url`, `jatos_gui_url`.
- The absence of an endpoint is never a gate; inferring endpoints from singular/plural forms is wrong;
  always check `jatos-api.yaml` together with `gui.routes`.
- Every change must carry a specification delta (`specs/<capability>/spec.md`).
