# jatos-mcp — an AI-client toolset for JATOS (MCP and CLI)

[中文說明（Traditional Chinese）](README.zh-TW.md)

<!-- mcp-name: io.github.SCgeeker/jatos-mcp -->

jatos-mcp lets an AI client (Claude or any other MCP client) package, check and deploy studies
to a [JATOS](https://www.jatos.org/) server and retrieve their results. It works for any study
JATOS can run: OSWeb, lab.js, jsPsych, PsychoPy, SurveyJS, games or hand-written HTML.

Licence: Apache-2.0. Verified against JATOS 3.11.2 and 3.11.3 (REST API 1.1.0).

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
   If git asks for credentials or reports that the repository is not found, stop and tell me:
   the repository may not be public yet.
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

## What it does

| Tool | Purpose | Changes the server |
|---|---|---|
| `check_jatos_study`, `build_jatos_study` | static check; packaging, including adopting a native export | no |
| `import_jatos_study` | deploy: new import or in-place update | **yes**, needs `JATOS_ALLOW_DEPLOY` |
| `check_jatos_study_input`, `check_jatos_study_identity`, `export_jatos_study` | compare study input and identity with the server; download a study's JATOS export | no |
| `delete_jatos_study`, `delete_jatos_component` | delete a study or component **with no results** | **yes**, needs `JATOS_ALLOW_DELETE` |
| `get_jatos_status`, `list_jatos_studies`, `get_jatos_study_url`, `list_jatos_batches` | connection, studies, participant links, batches | no |
| `list_jatos_results`, `export_jatos_results`, `export_jatos_result_files` | discover results; flatten to CSV; raw data and uploaded files | no |

The deployment unit is a **study source directory**: an unpacked `.jzip`, one `.jas` file plus
the assets directory, with the study and component uuids fixed in the `.jas`. Native exports
(lab.js, jsPsych Builder, OSWeb, …) change their uuids on every export, so they are adopted
into a source first with `build_jatos_study(adopt_from=…)`; `import_jatos_study` refuses them
otherwise.

## What it does not do

- It does not generate scripts or test task logic. That belongs to a toolset per script type,
  such as `opensesame-osweb-mcp` for OpenSesame, which hands over a study source directory.
- It has no batch or session write tools. That is a policy: those are state that running
  participants read.
- It does not modify JATOS.

## Configuration

| Variable | Meaning |
|---|---|
| `JATOS_CREDENTIALS_FILE` | file of server blocks (`- name`, `url: …`, a `jap_…` token line); a token is matched by URL so it never enters the conversation |
| `JATOS_TOKEN` | fallback token |
| `JATOS_ALLOW_DEPLOY` | `1` or `true` enables `import_jatos_study`; set by a person, never by the agent |
| `JATOS_ALLOW_DELETE` | `1` or `true` enables the delete tools; independent of the deploy gate |
| `JATOS_MCP_AUDIT_LOG` | audit log path (JSON Lines), default `~/.jatos-mcp/audit.jsonl`; tokens are never written |
| `JATOS_URL` | server for the `jatos://studies` resource, with `JATOS_TOKEN` |

Environment variables are read when the MCP server starts. After changing a user-level variable,
restart the MCP client, not just the server.

## Known limits

- Participants who started before an in-place update keep running the old version, and their
  data goes into the same component. Record `jatos.studyInput.jatos_mcp_build_id` with each
  result to tell versions apart.
- A study that loads `/assets/javascripts/jatos.js` by absolute path fails on a server with a URL
  base path; the import refuses it. Load `jatos.js` relatively, also from pages in subfolders.
- Identity checks only see studies the token's user is a member of.

## Documentation

- [User manual (Traditional Chinese)](docs/manual.zh-TW.md)
- [`openspec/changes/add-jatos-study-toolset/`](openspec/changes/add-jatos-study-toolset/) — proposal, design decisions D1–D13, tasks and specification
