# add-jatos-study-toolset — generalise the JATOS client from OpenSesame-only to any study

> English translation of
> [`openspec/changes/archive/2026-12-30-add-jatos-study-toolset/proposal.md`](../../openspec/changes/archive/2026-12-30-add-jatos-study-toolset/proposal.md).
> The original is authoritative; if the two differ, follow the original.

## Why

JATOS has only one requirement for a script: a component is an HTML page that loads `jatos.js`. The
official examples therefore cover surveys (SurveyJS, forms), behavioural experiments (OSWeb, jsPsych,
lab.js, PsychoPy, PsyToolkit), single-player games (Phaser, p5.js, WebGL) and real-time multi-player
interaction.

But our existing JATOS client lives in Server A of `opensesame-osweb-mcp`, and it has two halves:

| This half does **not** depend on the script type | This half is **tied** to OpenSesame |
|---|---|
| connection and credential resolution, URL normalisation, passing error bodies through | `_make_jzip`/`_build_jzip_manifest` take an `OSExperiment` object as input |
| deploy gate, overwrite gate, lock check, in-place update, keeping online settings | `componentList` is fixed to one component (`"OSWeb experiment"`) |
| study-code participant links, read-only batch discovery | study identity is stored in the `.osexp` as `set jatos_uuid` |
| results discovery and export, audit log | `build_id` is injected into the OpenSesame script and recorded per row by the logger |

The left half has been accepted on three real servers and is the most expensive asset of the project;
the right half lets it serve only one kind of script. Rewriting the left half for every new script
toolset (jsPsych, surveys, games) is duplication that should not happen.

## Scope (owner's ruling, 2026-12-14)

1. **Only packaging, checking, deployment and results retrieval of scripts.**
2. **No generation or testing of scripts.** Each kind of script needs its own toolset, as
   `opensesame-osweb-mcp` is for OpenSesame.
3. The code lives on a new branch of the fork `SCgeeker/JATOS-MCP-dev`.

The boundary that follows from point 2: "checking" means **deployment-layer** static checks (it
packages, JATOS accepts it, `jatos.js` is wired up). Whether the task logic, the screens or the timing
are correct is "testing" for each script toolset, and this toolset does not touch it. The "headless run
verification" and "per-type extensions" of the original draft are therefore **moved out** of this
toolset.

## What Changes

- **New capability `jatos-study`**: defines the "study source directory", the type-agnostic hand-over
  interface (one `.jas` plus one assets directory, i.e. what an unpacked `.jzip` looks like).
- **New package `jatos-mcp/`** (Python 3.13/uv/`mcp[cli]`/`httpx`, no dependency on `libopensesame`).
- **Tools** (provisional names; verbs from the existing allowed list):

  | Tool | Origin | Description |
  |---|---|---|
  | `build_jatos_study` | new | source directory → `.jzip`; deterministic output; writes `build_id` |
  | `check_jatos_study` | new | static checks: manifest, identity, files, `jatos.js` wiring |
  | `import_jatos_study` | moved + generalised `jatos_import_study` | multi-component; the three gates, in-place update and keeping online settings are all carried over |
  | `get_jatos_status`, `list_jatos_studies` | moved | connection, token, study list |
  | `get_jatos_study_url`, `list_jatos_batches` | moved | study-code participant links; batches read-only |
  | `list_jatos_results`, `export_jatos_results` | moved + extended | result data assumes no format; adds uploaded files (`/results/files`) |

- **CLI**: a command-line entry point to the same functions, for people and scripts.
- **Moving means copying, not cutting**: this change **does not modify** `opensesame-osweb-mcp`.

## Not in this change

- Any script generation, templates, headless runs or screenshots.
- Writing batches, batch sessions or group sessions (policy carried over; see design D7).
- Modifying JATOS itself (`app/`, `modules/`, `conf/`).
- Switching `opensesame-osweb-mcp` to call this toolset (a separate change).

## Open questions

> Items 1 and 2 were ruled on 2026-12-14: **Apache-2.0**; **the first CLI version has no deploy**.

1. **Licence**: `opensesame-mcp` declares `GPL-3.0-or-later`; this fork is JATOS's `Apache-2.0`. If the
   former's code moves here, which licence does `jatos-mcp/` take? (design D8)
2. **Deploy gate for the CLI**: the MCP gate relies on "the server reads the environment variable at
   start-up and the agent cannot change it". The CLI is started from a shell, and an agent with a shell
   can write `JATOS_ALLOW_DEPLOY=1 …` itself, which makes the gate meaningless. Should the CLI have a
   deploy command? (design D6)
3. **Where `build_id` goes**: the proposal puts it in a reserved key of `studyInput`; its behaviour on
   in-place update needs testing. (design D5)
4. **Multi-player studies**: this toolset packages and deploys `groupStudy: true` studies as usual, but
   the batch/group sessions used by conditional assignment and multi-player state stay read-only.
   Confirm this is what you want. (design D7)

## Impact

- Added: `jatos-mcp/` (this branch). Does not affect JATOS's sbt build or tests.
- Specifications affected: adds `jatos-study`; the type-agnostic requirements of `mcp-interface` and
  `jatos-pipeline` are moved in one by one during implementation (tasks §3).
- Acceptance fixtures: the fork's existing `test/resources/potato_compass.jzip`, plus the official
  examples Hello World, jsPsych Go/NoGo, SurveyJS questionnaire and 2048 (downloaded into
  `jatos-mcp/tests/fixtures/`; each licence must be checked).
- Risk: in-place update on **multi-component** studies has no real-server evidence yet (all existing
  acceptance runs are single-component).
