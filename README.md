# jatos-mcp — an AI-client toolset for JATOS (MCP and CLI)

[中文說明（Traditional Chinese）](README.zh-TW.md)

<!-- mcp-name: io.github.SCgeeker/jatos-mcp -->

jatos-mcp lets an AI client (Claude or any other MCP client) package, check and deploy studies
to a [JATOS](https://www.jatos.org/) server and retrieve their results. It works for any study
JATOS can run: OSWeb, lab.js, jsPsych, PsychoPy, SurveyJS, games or hand-written HTML.

> **Status: packaging, checking, deployment and results retrieval are all implemented, and all
> tests pass.** Accepted on local JATOS 3.11.2 and 3.11.3 (see
> [`openspec/changes/archive/2026-12-30-add-jatos-study-toolset/tasks.md`](openspec/changes/archive/2026-12-30-add-jatos-study-toolset/tasks.md)).
> Reading study and batch properties (`get_jatos_study_properties`) was also tested read-only on two
> public JATOS servers (see
> [`openspec/changes/archive/2026-12-30-add-jatos-properties-read/tasks.md`](openspec/changes/archive/2026-12-30-add-jatos-properties-read/tasks.md)).
> Licence: Apache-2.0 (see `LICENSE`).

## Install

Python 3.10 or later and [uv](https://docs.astral.sh/uv/). Releases are distributed from this
GitHub repository (not PyPI):

```bash
uv tool install git+https://github.com/SCgeeker/jatos-mcp   # installs jatos-mcp and jatos-cli
jatos-cli --help                                            # command line (no deploy, no delete)
uv tool upgrade jatos-mcp                                   # later, to update
```

`uv tool dir --bin` shows where the two commands are; an MCP client started from the desktop
may need that full path.

### Let an AI agent on your computer install it

Paste this prompt into an AI agent that can run commands on your computer (Claude Code,
Claude Desktop with a shell, or similar). It installs the package, registers the server
with your MCP client and checks the connection, without ever seeing your token.

```text
Install the jatos-mcp MCP server from https://github.com/SCgeeker/jatos-mcp on this computer
and connect it to my MCP client. Follow these steps and report the result of each.

1. Check that uv is installed (`uv --version`). If it is not, install it with the official
   installer from https://docs.astral.sh/uv/getting-started/installation/ and open a new shell.
2. Install the package from GitHub:
   `uv tool install git+https://github.com/SCgeeker/jatos-mcp`
3. Find where the commands were installed with `uv tool dir --bin`, and check that
   `<that folder>/jatos-cli --help` runs. Use the full path of `<that folder>/jatos-mcp`
   (`jatos-mcp.exe` on Windows) as <command> below, because desktop apps may not see the
   shell's PATH.
4. Ask me which MCP client I use, then register the server in it:
   - Claude Code: `claude mcp add jatos --scope user -e JATOS_CREDENTIALS_FILE=<file> -- <command>`
   - Claude Desktop or another client: add this under "mcpServers" in its configuration file:
     "jatos": {"command": "<command>", "args": [], "env": {"JATOS_CREDENTIALS_FILE": "<file>"}}
5. For <file>, ask me for the path of my JATOS credentials file. If I have none, create one
   at ~/.jatos-mcp/tokens.txt with this layout and let me fill in the token myself:
       - lab
         url: https://my-jatos-server.example.org
         jap_PASTE_YOUR_TOKEN_HERE
   Never ask me to paste a token into the chat, and never print, copy or log a token.
6. Do not set JATOS_ALLOW_DEPLOY or JATOS_ALLOW_DELETE. Those gates are for me to open.
7. Tell me to restart the MCP client. After the restart, call the tool get_jatos_status with
   my server URL and report the API version and the number of studies it sees.

To update later: `uv tool upgrade jatos-mcp`.
```

### From source

```bash
git clone https://github.com/SCgeeker/jatos-mcp.git
cd jatos-mcp
uv sync
uv run pytest                      # optional
uv run jatos-mcp                   # MCP server on stdio
uv run jatos-cli --help            # command line (no deploy, no delete)
```

`python src/jatos_mcp/server.py` and `python src/jatos_mcp/cli.py` also work, for existing
configurations that start the server as a script.

### MCP client configuration

From a source checkout, use `"command": "uv", "args": ["run", "--directory", "/path/to/jatos-mcp", "jatos-mcp"]` instead.

```json
{
  "mcpServers": {
    "jatos": {
      "command": "/full/path/to/jatos-mcp",
      "env": { "JATOS_CREDENTIALS_FILE": "/path/to/jatos_tokens.txt" }
    }
  }
}
```

## Tools

| MCP tool | Purpose | Changes the server |
|---|---|---|
| `check_jatos_study`, `build_jatos_study` | static check; packaging, including adopting a native export | no |
| `import_jatos_study` | deploy: new import or in-place update | **yes** (a person must set `JATOS_ALLOW_DEPLOY`) |
| `check_jatos_study_input`, `check_jatos_study_identity`, `export_jatos_study` | compare study input before import; compare identity (uuid collisions, same title, locked, leftover components); download a study's JATOS export | no |
| `delete_jatos_study`, `delete_jatos_component` | delete a study or component **with no results** | **yes** (a person must set `JATOS_ALLOW_DELETE`, independent of the deploy gate) |
| `get_jatos_status`, `list_jatos_studies`, `get_jatos_study_url`, `list_jatos_batches` | connection, studies, participant links, batches (with their properties) | no |
| `get_jatos_study_properties` | read a study's full properties, its components and batches (members as a count only) | no |
| `list_jatos_results`, `export_jatos_results`, `export_jatos_result_files` | discover results; flatten to CSV; raw data and uploaded files as they are | no |

`export_jatos_results` also writes `<name>.results.csv` with one row per result, including participants who
left no data (`data_status`: `data`, `no_rows` or `no_data_file`). Count recruitment and dropout from this
file; the main CSV has trial rows only. `jatos_result_id`, `worker_id` and `studyState` are always JATOS's own
values: a script variable of the same name is kept in `script_<name>` and listed in `renamed_columns`.

`export_jatos_result_files` refuses a folder that holds result files from an earlier export which the new one
would not overwrite. Use a new folder for each selection.

Deployment accepts only a **converted study source directory**: native exports (lab.js, jsPsych
Builder, OSWeb, …) must first be adopted with `build_jatos_study(adopt_from=…)`, or they are
refused. The command line has no deploy or delete command, by design (design D6).

If a source's uuids collide with **another** study on the server (a copied source, an example used
as a starting point), the import is refused before anything is uploaded; give the source a new
identity with `build_jatos_study(new_identity=True)`. Deletion is limited to items without results:
a single result refuses it (design D12, D13).

This toolset is a standalone Python package; it does not depend on JATOS and does not modify it.
The authority for checking endpoints is the matching JATOS release's
[`jatos-api.yaml`](https://github.com/JATOS/JATOS/blob/v3.11.3/jatos-api.yaml) together with
[`modules/gui/conf/gui.routes`](https://github.com/JATOS/JATOS/blob/v3.11.3/modules/gui/conf/gui.routes)
(only the latter has parameter names, optionality and defaults). The toolset was first developed
in a fork of the JATOS source; the development record is in `openspec/changes/archive/2026-12-30-add-jatos-study-toolset/`.

## What it does

For **any** study JATOS can run (one or more HTML components that load `jatos.js`, plus assets),
it provides four things:

| Capability | Description |
|---|---|
| Packaging | study source directory → `.jzip` |
| Checking | static checks before going online (manifest, files, `jatos.js` wiring) |
| Deployment | import into JATOS; in-place update of an existing study; a deploy gate controlled by a person |
| Results retrieval | discover results; export result data and uploaded files |

## What it does not do

- **It does not generate scripts or test their task logic.** Generating and testing each kind of
  script (OpenSesame/OSWeb, jsPsych, SurveyJS, games, …) belongs to **its own toolset**, such as
  `opensesame-osweb-mcp` for OpenSesame (in development, currently used for personal research).
  Those toolsets produce a study source directory and hand it to this toolset for deployment.
- **It has no batch or session write tools** (the same policy as `opensesame-osweb-mcp`; a choice,
  not a limitation).
- **It does not modify JATOS itself.**

## Configuration

| Variable | Meaning |
|---|---|
| `JATOS_CREDENTIALS_FILE` | file of server blocks (`- name`, `url: …`, a `jap_…` token line); a token is matched by URL so it never enters the conversation |
| `JATOS_TOKEN` | fallback token; sent only to the server named by `JATOS_URL`, so set both |
| `JATOS_ALLOW_DEPLOY` | `1` or `true` enables `import_jatos_study`; set by a person, never by the agent |
| `JATOS_ALLOW_DELETE` | `1` or `true` enables the delete tools; independent of the deploy gate |
| `JATOS_MCP_AUDIT_LOG` | audit log path (JSON Lines), default `~/.jatos-mcp/audit.jsonl`; tokens are never written |
| `JATOS_URL` | the server `JATOS_TOKEN` belongs to; also the server of the `jatos://studies` resource |

Environment variables are read when the MCP server starts. After changing a user-level variable,
restart the MCP client; reconnecting only the server is not enough.

## Known limits

- **Participants who started before an in-place update keep running the old version**, and their
  data goes into the same component. Record `jatos.studyInput.jatos_mcp_build_id` with each
  result to tell versions apart.
- **JATOS with a URL path prefix (`jatos.urlBasePath`)**: a study that loads the library by the
  absolute path `/assets/javascripts/jatos.js` cannot load it on such a server (404 in testing), so
  `import_jatos_study` refuses it before sending any request; use the relative path `jatos.js`.
  Import, participation, results retrieval and in-place update were tested on JATOS 3.11.3 with a
  `/lab/` prefix.
- **Component pages in an assets subfolder must still use `jatos.js`**, not `../jatos.js`: JATOS
  serves every component at `/publix/<study result>/<component uuid>/start`, so going up one level
  returns 404. `check_jatos_study` warns about this (`JATOS_JS_PARENT_PATH`).
- Identity checks only see studies the token's user is a member of. If a source's uuid belongs to a study you are not a member of, JATOS itself refuses the import with HTTP 403; the result then carries a `hint` pointing to `build_jatos_study(new_identity=True)`.
- **No direct editing of study or batch properties.** Batch properties (worker types, member limits, batchInput and so on) are read-only by policy (design D7); the six online study settings (`endRedirectUrl`, `studyEntryMsg`, comments, linearStudy, allowPreview, groupStudy) are kept on import, and other study properties change only by importing the source `.jas`. They can be read with `get_jatos_study_properties` and `list_jatos_batches`; change them in the JATOS web interface. JATOS REST API 1.1.0 does offer PATCH endpoints (`/studies/{id}/properties`, `/batches/{id}`); this is jatos-mcp's own design choice, not a JATOS limitation.
- Verified JATOS versions are 3.11.2 (full acceptance) and 3.11.3 (prefix test and properties reading), both REST API 1.1.0; properties reading was also checked on two public JATOS servers (REST API 1.1.0).

## Documentation

Every document has an English and a Chinese version; the Chinese ones are linked from
[README.zh-TW.md](README.zh-TW.md). The specification originals in the openspec directory are
authoritative (in Chinese, except the specification delta, which is in English); translations are in `docs/`.

- [`docs/manual.en.md`](docs/manual.en.md) — user manual: install, credentials, deploy and delete gates, common workflows, tool reference, troubleshooting
- [`docs/en/project.md`](docs/en/project.md) — project context, version targets, division of work with other toolsets
- [`docs/en/proposal.md`](docs/en/proposal.md) — why, what changes, open questions
- [`docs/en/design.md`](docs/en/design.md) — design decisions and reasons
- [`docs/en/tasks.md`](docs/en/tasks.md) — task list
- [`openspec/changes/archive/2026-12-30-add-jatos-study-toolset/specs/jatos-study/spec.md`](openspec/changes/archive/2026-12-30-add-jatos-study-toolset/specs/jatos-study/spec.md) — specification delta (`jatos-study`)

- [`openspec/specs/`](openspec/specs/) — current specification (`jatos-study`, `mcp-interface`); completed changes are in `openspec/changes/archive/`

Reading study and batch properties (change `add-jatos-properties-read`):

- [`docs/en/properties-proposal.md`](docs/en/properties-proposal.md) — why, rulings, what changes
- [`docs/en/properties-tasks.md`](docs/en/properties-tasks.md) — task list and real-server test record
- [`openspec/changes/archive/2026-12-30-add-jatos-properties-read/specs/jatos-study/spec.md`](openspec/changes/archive/2026-12-30-add-jatos-properties-read/specs/jatos-study/spec.md) — specification delta (`jatos-study`)
