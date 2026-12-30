# jatos-mcp user manual

[中文版](manual.zh-TW.md)

jatos-mcp lets an AI client (Claude or another agent that supports MCP) package, check and deploy studies
to JATOS for researchers, and retrieve the data. It works for any study that runs on JATOS: OSWeb, lab.js,
jsPsych, PsychoPy, SurveyJS, games or hand-written HTML.

This manual covers jatos-mcp 0.1.0; the verified JATOS versions are 3.11.2 and 3.11.3 (REST API 1.1.0).

## Contents

1. [What it does and does not do](#1-what-it-does-and-does-not-do)
2. [Install and start](#2-install-and-start)
3. [Connection and credentials](#3-connection-and-credentials)
4. [Two human gates: deploy and delete](#4-two-human-gates-deploy-and-delete)
5. [Common workflows](#5-common-workflows)
6. [Tool reference](#6-tool-reference)
7. [Refusals and troubleshooting](#7-refusals-and-troubleshooting)
8. [Known limits](#8-known-limits)
9. [Appendix A: the study source directory](#appendix-a-the-study-source-directory)
10. [Appendix B: terms](#appendix-b-terms)

---

## 1. What it does and does not do

| Capability | Description | Changes the server |
|---|---|---|
| Packaging | study source directory → `.jzip`; can adopt a native tool's export into the source | no |
| Checking | static checks before going online (`.jas`, files, `jatos.js` wiring) and identity comparison with the server | no |
| Deployment | import into JATOS; in-place update of an existing study | **yes**, a person must open the deploy gate |
| Results retrieval | discover results, flatten to CSV, retrieve data and uploaded files as they are | no |
| Clean-up | delete a study or component that has **no results at all** | **yes**, a person must open the delete gate |

It does **not**:

- **Generate scripts or test task logic.** That is the job of each script type's own toolset; for example,
  `opensesame-osweb-mcp` does it for OpenSesame. Those toolsets produce a study source directory and hand it
  to jatos-mcp for deployment.
- **Provide write tools for batches and sessions.** Batch sessions and group sessions are state that
  participants read and write at run time; changing them from outside changes an experiment in progress.
  This is a policy; the JATOS API itself can do it.
- **Modify JATOS itself.**

## 2. Install and start

You need Python 3.10 or later and [uv](https://docs.astral.sh/uv/). Like JATOS, jatos-mcp is distributed from
its GitHub repository, not from PyPI:

```bash
uv tool install git+https://github.com/SCgeeker/jatos-mcp   # installs jatos-mcp and jatos-cli
uv tool dir --bin                                           # the folder holding the two commands
uv tool upgrade jatos-mcp                                   # later, to update
```

To change the code or run the tests, install from source instead:

```bash
git clone https://github.com/SCgeeker/jatos-mcp.git
cd jatos-mcp
uv sync
uv run pytest            # optional: check the environment works
```

If you would rather not do it yourself, see section 2.3 to have an AI agent on your computer install it.

### 2.1 Connect an MCP client

For `command`, give the full path of `jatos-mcp` in the `uv tool dir --bin` folder (`jatos-mcp.exe` on
Windows): desktop apps may not see the shell's PATH. Add this to the MCP client's configuration file
(`.mcp.json` in the project root for Claude Code, `claude_desktop_config.json` for Claude Desktop):

```json
{
  "mcpServers": {
    "jatos": {
      "command": "/full/path/to/jatos-mcp",
      "env": {
        "JATOS_CREDENTIALS_FILE": "/path/to/jatos_tokens.txt"
      }
    }
  }
}
```

When running from source, replace `command`/`args` with `"uv"` and
`["run", "--directory", "/path/to/jatos-mcp", "jatos-mcp"]`.
Claude Code can also register it with a command:
`claude mcp add jatos --scope user -e JATOS_CREDENTIALS_FILE=/path/to/jatos_tokens.txt -- /full/path/to/jatos-mcp`.

Leave out `JATOS_ALLOW_DEPLOY` and `JATOS_ALLOW_DELETE` for now; open them when needed as described in
section 4.

After configuring, reconnect the server (`/mcp` in Claude Code); the client should list 16 tools,
2 resources and 1 prompt.

### 2.2 Command line

The command line provides checking, packaging and every read-only operation, and **has no deploy or delete
command**. This is deliberate: on the command line, an agent with a shell could set an environment-variable
gate on the same line and call the command, which amounts to no gate at all.

```bash
jatos-cli --help
jatos-cli check  ./my-study
jatos-cli build  ./my-study --out ./dist/my-study.jzip
jatos-cli status --url http://localhost:9000
jatos-cli results --url https://jatos.example.org 1234
```

`jatos-cli` is the command installed by `uv tool install`; inside a source checkout it is `uv run jatos-cli`.

| Command | Tool |
|---|---|
| `check`, `build` | `check_jatos_study`, `build_jatos_study` |
| `check-identity`, `check-input` | `check_jatos_study_identity`, `check_jatos_study_input` |
| `status`, `studies`, `url`, `batches` | `get_jatos_status`, `list_jatos_studies`, `get_jatos_study_url`, `list_jatos_batches` |
| `properties` | `get_jatos_study_properties` |
| `results`, `export-results`, `export-files`, `export-study` | `list_jatos_results`, `export_jatos_results`, `export_jatos_result_files`, `export_jatos_study` |

### 2.3 Let an AI agent on your computer install it

Paste the prompt below into an AI agent that can run commands on your computer (Claude Code, Claude Desktop
with a shell, or similar). It installs the package, registers the server with your MCP client, creates a
credentials-file template and checks the connection.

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

The prompt deliberately does three things: you fill the token into the credentials file yourself, so it never
passes through the conversation; the agent does not touch the deploy and delete gates; and it ends by
confirming the installation with `get_jatos_status`. The same prompt is in the
[README](../README.md#let-an-ai-agent-on-your-computer-install-it).

## 3. Connection and credentials

### 3.1 Server URL

Give `url` as the JATOS server's root URL, for example `https://jatos.example.org` or
`http://localhost:9000`. A trailing `/` and `/jatos` are removed automatically. When the server has a URL
path prefix (`jatos.urlBasePath`), include it, for example `https://jatos.example.org/lab`.

### 3.2 Token

Create one in the JATOS web interface from the user menu at the top right → **API tokens**. Tokens start
with `jap_`. A token has the permissions of the user who created it: it can only see and change studies that
user is a member of.

A token need not pass through the conversation. When a tool's `token` parameter is left empty, it is taken
from these two sources in order:

1. the credentials file named by `JATOS_CREDENTIALS_FILE`, matched by `url`;
2. the `JATOS_TOKEN` environment variable, only when `url` is the server named by `JATOS_URL`.
   Without `JATOS_URL`, or for another server, the call is refused before any request is sent.

The credentials file is plain text, one block per server:

```text
- local
  url: http://localhost:9000
  jap_xxxxxxxxxxxxxxxxxxxxxxxx
- lab
  url: https://jatos.example.org
  jap_yyyyyyyyyyyyyyyyyyyyyyyy
```

`- name` starts a block, the `url:` line gives the URL, the line starting with `jap_` gives the token, and
any other line (for example an expiry note) is ignored. `localhost`, `127.0.0.1` and `::1` count as the same
host, but different ports are different servers.

No response, error message or audit record contains any part of a token.

### 3.3 Check the connection

`get_jatos_status` returns the API version, the token's name, whether it is active, and how many studies it
can see. Credential problems are reported as five different cases, each with its own message: no source
configured, the source cannot be read, this server is not in the source, the server refuses, the server
cannot be reached.

> Do not use `/jatos/api/v1/admin/status` to judge whether a token is valid. It is an administrator-only
> endpoint; an ordinary user's token gets `INVALID_API_TOKEN`, which looks like a broken token but is only
> a lack of permission.

## 4. Two human gates: deploy and delete

Each tool that changes the server has its own environment-variable gate, **which only a person can open**.
The agent does not, and should not, change configuration files or environment variables itself.

| Gate | Tools it controls | Value that opens it |
|---|---|---|
| `JATOS_ALLOW_DEPLOY` | `import_jatos_study` | `1` or `true` |
| `JATOS_ALLOW_DELETE` | `delete_jatos_study`, `delete_jatos_component` | `1` or `true` |

The two gates do not substitute for each other: the deploy gate does not allow deleting, and the delete gate
does not allow deploying. With a gate closed the tool always refuses, without even creating a `.jzip`.

Environment variables are read **when the MCP server starts**. There are two ways to open a gate:

| Approach | How | Takes effect | Suited to |
|---|---|---|---|
| User-level environment variable | Windows: `[Environment]::SetEnvironmentVariable('JATOS_ALLOW_DEPLOY','1','User')`; macOS/Linux: add it to your shell profile | after **restarting the whole MCP client** | keeping it open |
| `env` in the MCP configuration file | add `"JATOS_ALLOW_DEPLOY": "1"` to the `env` of section 2.1 | after reconnecting the server | opening it for one project temporarily |

Two things to note:

- After changing a user-level environment variable, reconnecting only the server **does not work**. The
  server inherits the environment the client started with, so the client must be restarted.
- When editing the MCP configuration file, edit the one in **the root of the project that opened this
  session**. Editing the wrong file looks fine, but the gate does not open.

Every deployment, deletion and refusal is written to the audit log (JSON Lines), at the path given by
`JATOS_MCP_AUDIT_LOG`, default `~/.jatos-mcp/audit.jsonl`. Records name the study (`study_id`,
`study_uuid`) and say where the token came from (argument, credentials file, environment variable), never the
token itself.

## 5. Common workflows

Each workflow is described as "what you say to the agent" plus "the tools it calls". Parameter names are
given for checking; in practice the agent fills them in.

### 5.1 Deploy a study for the first time

Prerequisite: you have a study source directory (see Appendix A), for example produced by
`opensesame-osweb-mcp`, or an unpacked official JATOS example.

1. `check_jatos_study(source_dir)`: continue only with zero errors. Go through the warnings one by one;
   see section 7.2.
2. `check_jatos_study_identity(url, source_dir=…)`: confirm `combination` is `new` and there are no
   `collisions`.
3. A person opens the deploy gate.
4. `import_jatos_study(url, source_dir=…)`: returns `study_id`, `run_url` (the participant link) and
   `jatos_gui_url`.

If the server already has a study with the same title, step 4 refuses, because this is usually the same
study re-exported by a native tool with new uuids. Add `confirm_new_study=True` only when you are sure you
want another new study.

### 5.2 Adopt a native tool's export

lab.js builder, jsPsych Builder and OSWeb may change the uuids on every export, and PsychoPy, SurveyJS and
PsyToolkit have no `.jas` at all. **Do not deploy a native export directly**; adopt it into a long-lived
source directory first:

```text
build_jatos_study(source_dir="./my-study", adopt_from="./exports/my-study-v3.jzip")
```

- When the source directory does not exist yet or has no `.jas`, the first adoption creates it (an export
  without a `.jas` needs `study_title`, and with several HTML files `components`). From then on the uuids are
  fixed.
- The export supplies the assets and each component's `htmlFilePath`, title and componentInput; the source
  keeps the uuids, title, `dirName`, studyInput, batches and other settings.
- Components pair by position; when the counts differ, give `component_map` (the source index for each
  exported component; `null` means a new component).
- Adoption **rewrites the source directory**; the old version stays in `<source>.adopt-backup/`. A result
  with errors is not swapped in.
- When the export's study uuid is not the source's, the result has `adopt.uuid_mismatch` with both uuids, and
  `adopt.notes` explains it. That is normal for lab.js and jsPsych Builder, which change the uuid on every
  export; OpenSesame/OSWeb keeps its uuid, so there it means **the wrong export was probably given**. The source
  keeps its own title, so the title comparison at import cannot see it: check before importing.

**The study is already on JATOS** (for example published earlier with OSWeb's "Publish to JATOS"): the first
adoption must be based on the online version, or the next import adds a component and makes the online one
inactive.

```text
export_jatos_study(url, study_uuid_or_id=1234, out_path="./seed.jzip")
build_jatos_study(source_dir="./my-study", adopt_from="./exports/latest.jzip", seed_from="./seed.jzip")
```

After adoption, deploy this study only with jatos-mcp. A native tool's publish feature replaces studyInput,
`endRedirectUrl` and the components, so the two must not be used alternately.

### 5.3 Update a study that is collecting data

An in-place update keeps the study id, participant links, all results, batches and batch sessions; it
replaces the scripts, assets, componentInput and studyInput. **Participants halfway through keep running the
old version**, and their data go into the same component; only build_id tells them apart (see 5.4).

1. `check_jatos_study_identity(url, source_dir=…)`: `combination` should be `update`; watch for the
   `deployer` hint (the last deployment may not have come from this tool) and `online_study.locked`.
2. `check_jatos_study_input(url, source_dir=…)`: lists differences if someone changed the study input in
   the JATOS web interface. To keep the online change, add `write_back=True` to write it back to the source.
3. `import_jatos_study(url, source_dir=…, overwrite_study_id=1234)`.

Updates are guarded by the conditions below; when the first call is refused, the message explains what this
update would change:

| Condition | Parameter needed |
|---|---|
| The server has a study with the same uuid | `overwrite_study_id`, equal to that study's id |
| The online study input differs from the source | `confirm_study_input_change=True`, or write it back to the source first |
| Different title; number of active components or total assets size differs by more than a factor of two; an online active component would be deactivated | `confirm_content_change=True` |
| The study is locked | unlock it in the JATOS web interface first |

Online settings that are **always kept**: `endRedirectUrl`, `studyEntryMsg`, comments, linearStudy,
allowPreview, groupStudy, and the comments and reloadable of every kept component. Fill in `endRedirectUrl`
yourself in the JATOS web interface; the `end_redirect_url` parameter is written only when the online value
is empty and never overwrites a value a person entered.

### 5.4 Make data carry a version mark

Every time it packages, jatos-mcp computes a 12-character `build_id` and puts it in
`jatos.studyInput.jatos_mcp_build_id`. Have the script record it in every piece of data it sends, for
example in jsPsych:

```js
jatos.onLoad(function () {
  jsPsych.data.addProperties({ build_id: jatos.studyInput.jatos_mcp_build_id });
});
```

When nothing in the assets reads this value, `check_jatos_study` gives the warning `BUILD_ID_NOT_READ`.
Packaging the same source twice gives the same `build_id`.

### 5.5 Retrieve data

1. `list_jatos_results(url, study_uuid_or_id=…)`: how many results, how many in each state (FINISHED,
   STARTED, ABORTED…), how many participants.
2. Choose one according to the shape of the data:
   - **One JSON object per line** (the common shape for OSWeb and jsPsych):
     `export_jatos_results(…, out_csv="data.csv")` flattens into one CSV whose first three columns are
     `jatos_result_id`, `worker_id`, `studyState`. Add `state="FINISHED"` for completed results only.
     Those three always hold JATOS's own values. If your script logged a variable of the same name, it is kept
     in `script_<name>` (for example `script_worker_id`), and `renamed_columns` in the response lists it.
   - **Any other shape, or uploaded files** (CSV, plain text, recordings, images):
     `export_jatos_result_files(…, out_dir="./raw")` writes them as they are, with an `index.csv` stating
     which component each piece of data belongs to. If the folder holds result files from an earlier export
     that this one would not overwrite, the export is refused and nothing is written; use a new folder. You can
     export again into the same folder after more results have come in.
3. Count participants from `<name>.results.csv`, which the export writes next to the main CSV (`results_csv` in
   the response): one row per result, including those without data. `data_status` is `data`, `no_rows` (a data
   file, but no row came from it) or `no_data_file`. The main CSV has trial rows only, so participants who left
   no data are not in it.
4. Check `unparsed_lines`, `results_without_rows`, `results_without_data_file` and
   `component_results_without_data_file` in the response: anything other than 0 or an empty list means some data
   is missing from the CSV.

`include_context=True` adds browser, screen, start time and similar columns to every row. Only results whose
participants reached the end have these fields, so **do not use their absence as a reason to exclude
participants**: that would exclude exactly everyone who left halfway.

The data-reading tools do not fetch a participant link by default (`with_run_url=False`), because asking JATOS
for a study code creates one on a batch that has no link. Use `get_jatos_study_url` when you need a link.

An MCP client can also run this whole workflow with the prompt `/download_jatos_data`.

### 5.6 uuid collisions

Starting from an example or someone else's study, or copying a source and changing it, keeps the original
uuids. `collisions` in `check_jatos_study_identity` lists component or batch uuids that collide with another
study; `import_jatos_study` refuses before uploading. The fix is to give the source a new identity:

```text
build_jatos_study(source_dir="./my-study", new_identity=True)
```

It replaces all study, component and batch uuids and writes them back to the source; the old `.jas` stays in
`<source>.identity-backup/`.

The identity check only sees studies the token's user is a member of. Official examples are imported by many
people, so their uuids may already belong to someone else's study on a shared server; JATOS then refuses the
upload with HTTP 403, and the result carries a `hint` that points to the same fix. When you start from an
official example on a shared server, use `new_identity=True` from the start.

### 5.7 Remove a study or component without results

Repeated imports leave inactive components behind, and practice studies pile up. Deletion is limited to
objects with **not a single result**:

1. `online_components` in `check_jatos_study_identity` lists each component's result count and whether it
   can be deleted.
2. A person opens the delete gate.
3. `delete_jatos_component(url, study_id=…, component_id=…, component_uuid=…)`, or
   `delete_jatos_study(url, study_id=…, study_uuid=…)`.

Both id and uuid are required, and they must point to the same object on the server. The result count is read
just before the DELETE, and the tool refuses if it cannot be read. An active component also needs
`confirm_active=True`. A locked study is always refused. **Do not delete a study whose links are still
circulating**: a participant who starts between reading the count and deleting is not seen.

### 5.8 Read a study's settings

To see what is set on the server without opening the web interface:

```text
get_jatos_study_properties(url, study_uuid_or_id=1234)
```

or `jatos-cli properties 1234 --url …`. The response has the study's properties (including the six online
settings kept on import), every component in order with its input, every batch with its member limits, worker
types, comments and input, and `member_count` (members' user names are never returned). `missing_fields` lists
properties the server did not send: they show as null but mean "unknown", not "empty". Inputs come as `raw`
(as stored) and `value` (parsed JSON); compare `value`, because JATOS may re-space the stored text. The call
sends one GET for that study only and does not create a study code. To change a setting, use the JATOS web interface.

## 6. Tool reference

No tool throws an exception. On success a tool returns an object with `ok: true`, a one-line `summary` and its
own fields; on failure `ok: false` plus `error`. Tools that act on one study always carry `study_id`,
`study_uuid`, `run_url` and `jatos_gui_url`.

### 6.1 Local (no server connection)

| Tool | Parameters | Main return fields |
|---|---|---|
| `check_jatos_study` | `source_dir` | `ok` (zero errors), `errors`, `warnings`, `study`, `components`, `wiring` |
| `build_jatos_study` | `source_dir`, `out_path`, `adopt_from`, `seed_from`, `component_map`, `components`, `study_title`, `new_identity` | `jzip_path`, `sha256`, `build_id`, `study_uuid`, `component_uuids`, `warnings` |

### 6.2 Read-only (GET only, or the POST used to fetch results)

| Tool | Parameters | Main return fields |
|---|---|---|
| `get_jatos_status` | `url`, `token` | `api_version`, `token_name`, `token_active`, `study_count` |
| `list_jatos_studies` | `url`, `token` | study list: `id`, `uuid`, `title`, `locked` |
| `get_jatos_study_url` | `url`, `study_uuid`, `batch_id`, `worker_type` | `run_url` (study-code link), `study_code` |
| `list_jatos_batches` | `url`, `study_uuid_or_id` | each batch's `active_worker_types`, `is_default`, member limits (`maxActiveMembers`, `maxTotalMembers`, `maxTotalWorkers`), `uuid`, `comments`, `batch_input` |
| `get_jatos_study_properties` | `url`, `study_uuid_or_id` | `study` (all study properties, `study_input` as `raw` and parsed `value`), `components` (in order, with `component_input`), `batches`, `member_count` (no user names), `missing_fields`; one GET, no study code |
| `check_jatos_study_identity` | `url`, `source_dir` | `combination`, `collisions`, `advice`, `online_study`, `online_components`, `deployer` |
| `check_jatos_study_input` | `url`, `source_dir`, `write_back` | `same`, `only_in_source`, `only_on_server`, `changed`, `written_back` |
| `export_jatos_study` | `url`, `study_uuid_or_id`, `out_path` | `jzip_path`, `bytes` |
| `list_jatos_results` | `url`, `study_uuid_or_id`, `batch_id`, `with_run_url` | `result_total`, `by_state`, `worker_count` |
| `export_jatos_results` | `url`, `study_uuid_or_id`, `out_csv`, `batch_id`, `component_id`, `state`, `include_context`, `with_run_url` | `out_csv`, `row_count`, `renamed_columns`, `results_csv`, `result_count`, `unparsed_lines`, `results_without_rows`, `results_without_data_file`, `component_results_without_data_file` |
| `export_jatos_result_files` | `url`, `study_uuid_or_id`, `out_dir`, `batch_id`, `state` | `out_dir`, `index_json`, `index_csv`, counts, `component_results_without_content` |

`check_jatos_study_input(write_back=True)` rewrites the local source `.jas`, not the server.

### 6.3 Changes the server

| Tool | Gate | Parameters | Main return fields |
|---|---|---|---|
| `import_jatos_study` | `JATOS_ALLOW_DEPLOY` | `url`, `source_dir`, `jzip_dir`, `overwrite_study_id`, `confirm_content_change`, `confirm_study_input_change`, `confirm_new_study`, `end_redirect_url` | `study_id`, `run_url`, `build_id`, `components` (matched/added/deactivated), `preserved_settings`, `online_dir_name`, `notices` |
| `delete_jatos_study` | `JATOS_ALLOW_DELETE` | `url`, `study_id`, `study_uuid` | the deletion result and a read-back confirmation |
| `delete_jatos_component` | `JATOS_ALLOW_DELETE` | `url`, `study_id`, `component_id`, `component_uuid`, `confirm_active` | the deletion result and a read-back confirmation |

### 6.4 Resources and prompt

| Name | Kind | Purpose |
|---|---|---|
| `server://build` | resource | fingerprint of the running server's code. When the code changed but the client did not reconnect, use it to tell whether the server still has the old version loaded |
| `jatos://studies` | resource | study list; needs `JATOS_URL` and `JATOS_TOKEN` set in the environment |
| `download_jatos_data` | prompt | guided workflow for retrieving data (section 5.5) |

## 7. Refusals and troubleshooting

### 7.1 Deployment refused

Every refusal happens before the upload, so nothing is left on the server.

| Message keyword | Cause | What to do |
|---|---|---|
| `JATOS_ALLOW_DEPLOY` not set | the deploy gate is closed | a person opens it as in section 4, then restarts the client or reconnects |
| `source_dir` is a file | a `.jzip` or native export was given | adopt it first with `build_jatos_study(adopt_from=…)` (5.2) |
| check errors (such as `COMPONENT_UUID_MISSING`) | the source is not converted or not valid | see 7.2 |
| a study with the same title exists | most likely a re-export with new uuids | adopt with `seed_from`; use `confirm_new_study=True` only for a truly new study |
| `overwrite_study_id` missing or wrong | it would overwrite an online study | read the differences the message lists, then give the right id |
| study input differs | someone changed it in the web interface | `check_jatos_study_input(write_back=True)` or `confirm_study_input_change=True` |
| content-size difference | title, component count or size changed a lot | after confirming you picked the right source, `confirm_content_change=True` |
| locked | the study is locked on JATOS | a person unlocks it in the web interface |
| component/batch uuid belongs to another study | uuid collision | `build_jatos_study(new_identity=True)` (5.6) |
| absolute path `/assets/javascripts/jatos.js` | the server has a path prefix, so it would 404 | change it to the relative path `jatos.js` |

The tools' messages are written in Chinese; the keywords above describe them.

### 7.2 Errors and warnings of `check_jatos_study`

**Errors** (JATOS refuses it, or it breaks once online):

| Code | Meaning |
|---|---|
| `JAS_VERSION` | the `.jas` `version` is not 0, 2 or 3 |
| `TITLE_MISSING`, `TITLE_TOO_LONG` | no title, or longer than 255 characters |
| `DIRS_MULTIPLE`, `ASSETS_DIR_MISSING` | the top level is not exactly one assets directory |
| `DIRNAME_MISSING`, `DIRNAME_INVALID` | `dirName` missing or containing invalid characters |
| `STUDY_UUID_MISSING`, `COMPONENT_UUID_MISSING`, `COMPONENT_UUID_DUPLICATE` | identity incomplete or duplicated |
| `NO_COMPONENTS`, `HTML_PATH_MISSING`, `HTML_PATH_INVALID` | a problem with the components or their `htmlFilePath` |
| `HTML_FILE_MISSING`, `HTML_PATH_ESCAPES` | the file does not exist, or the path leaves the assets directory |
| `INPUT_NOT_TEXT`, `INPUT_INVALID_JSON` | studyInput/componentInput is not valid JSON text |
| `WORKER_TYPE_UNKNOWN` | `allowedWorkerTypes` has a type JATOS does not know |
| `SYMLINK` | the assets contain a symlink |

**Warnings** (they do not block deployment, but go through each one):

| Code | Meaning | When it is acceptable |
|---|---|---|
| `NO_JATOS_JS` | a component's HTML does not load `jatos.js` | when a framework injects it at run time |
| `JATOS_JS_PARENT_PATH` | the library is loaded by a path going up a level, such as `../jatos.js` | never: JATOS serves every component at `/publix/<study result>/<component uuid>/start`, so going up a level gives 404; write `jatos.js` |
| `NO_SUBMIT_CALL`, `NO_END_CALL` | no call that sends data or ends the study was found | when a framework wraps `jatos.*` (lab.js, OSWeb, PsychoJS) |
| `BUILD_ID_NOT_READ` | the script does not read `jatos_mcp_build_id` | when you are sure you will not update during data collection |
| `ABSOLUTE_PATH`, `PLAIN_HTTP` | resources loaded by absolute path or `http://` | rarely; breaks on another server or under HTTPS |
| `DIRNAME_MISMATCH` | the directory name differs from `dirName` | usually; JATOS renames it on import |

Warnings are only the result of a static scan. To confirm a study really sends data, run it once; that is the
job of each script toolset.

### 7.3 Other

| Situation | Cause | What to do |
|---|---|---|
| The environment variable was changed, but the tool still says the gate is closed | the server inherits the environment the client started with | restart the MCP client, or check that you edited the right `.mcp.json` |
| A bug was fixed, but the behaviour is still old | the client still has the old server loaded | read `server://build` to compare fingerprints, and reconnect the server |
| `run_url` is `null` | data-reading tools do not fetch links by default, or the batch does not allow that worker type | look at `run_url_error`; use `get_jatos_study_url` or `list_jatos_batches` |
| Import fails with HTTP 403 although the identity check found no collision | the uuid belongs to a study you are not a member of (common with official examples on shared servers) | follow the `hint`: `build_jatos_study(new_identity=True)` (5.6) |
| After import the assets directory name has an extra `_2` | the server already has a directory with that name | normal; `online_dir_name` in the response is the actual name |
| JATOS's `loader.bat` fails on Windows when started from another drive | the script changes directory without changing drive | switch to the drive JATOS is on before starting it |

## 8. Known limits

- **Updating during data collection**: participants who started before the update run the old version, and
  their data go into the same component; only build_id tells them apart.
- **The deletion time window**: a participant who starts between the count check and the DELETE is not seen.
- **Identity comparison only sees studies the token's user is a member of.** A collision with another user's
  study is only found at the JATOS import step (HTTP 403, with a `hint` in the result).
- **Servers with a URL path prefix**: a study that loads `jatos.js` by absolute path is refused; every other
  function was tested under a `/lab/` prefix.
- **Group studies** can be packaged, deployed and have their data retrieved, but were not tested with several
  participants taking part at once.
- **No direct editing of study or batch properties.** Batch properties (worker types, member limits, batchInput and so on) are read-only by policy (design D7); the six online study settings (`endRedirectUrl`, `studyEntryMsg`, comments, linearStudy, allowPreview, groupStudy) are kept on import, and other study properties change only by importing the source `.jas`. They can be read with `get_jatos_study_properties` and `list_jatos_batches`; change them in the JATOS web interface. JATOS REST API 1.1.0 does offer PATCH endpoints (`/studies/{id}/properties`, `/batches/{id}`); this is jatos-mcp's own design choice, not a JATOS limitation.
- **A static check is not a run-time verification**; see section 7.2.

## Appendix A: the study source directory

A source directory is what an unpacked JATOS `.jzip` looks like:

```text
my-study/
├── my-study.jas      # study properties file (JSON, "version": "3")
└── <dirName>/        # assets: HTML, JS, CSS, media
    ├── index.html    # the file componentList[i].htmlFilePath points to
    └── …
```

A study exported from JATOS, and each official example on jatos.org, is a valid source directory once
unzipped. The full rules (identity, `jatos.js` wiring, ownership of studyInput) are in the hand-over contract
document.

## Appendix B: terms

| Term | Meaning |
|---|---|
| study | one study on JATOS, with its own id, uuid and participant links |
| component | one HTML page in a study, run in order |
| batch | the unit that links and results belong to; each switches the five worker types on or off |
| worker type | the kind of participant link: Personal Single/Multiple, General Single/Multiple, MTurk |
| study code | the code in the participant link `<url>/publix/<code>` |
| `.jas` | the study properties file, the JSON inside a `.jzip` |
| `.jzip` | JATOS's study archive (zip) |
| studyInput | study-level JSON settings, read by scripts as `jatos.studyInput` |
| source directory | the long-lived copy of a study with fixed identity, from which every deployment starts |
| adopt | merge a native tool's export into the source directory, keeping the source's identity |
| in-place update | re-import with the same uuid, keeping id, links and results |
| build_id | the 12-character version mark computed at every packaging |
