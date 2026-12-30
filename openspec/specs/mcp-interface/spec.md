# mcp-interface Specification

## Purpose
Defines the contract between the MCP tools and their callers: naming, response shape, errors, gates, credentials,
audit logging, participant links, and how requests to the JATOS REST API are made and reported.

## Requirements

### Requirement: Tool names are verb_noun from an allowed verb set

Every MCP tool SHALL be named `<verb>_<noun>` in snake_case, verb first. The verb SHALL be one of `open`,
`list`, `get`, `set`, `save`, `build`, `run`, `check`, `import`, `export`, `delete`. A new verb SHALL NOT be
used before it is added to this requirement. The rule covers tools only: a resource is named by its URI and a
prompt by its own name.

#### Scenario: Every registered tool uses an allowed verb

- **WHEN** the server's registered tools are listed
- **THEN** each name SHALL start with one of the allowed verbs followed by `_`

### Requirement: A successful call returns one structured object

A successful tool call SHALL return a single JSON object carrying `ok: true` and its structured result as
top-level keys. A tool whose outcome can be said in one line SHALL say it in `summary`. A handler SHALL NOT
build a second envelope around the object. `list_jatos_studies` is the one exception: it SHALL return the list
of studies itself, and a failure as a single entry holding `error`.

#### Scenario: A success is one object with ok

- **WHEN** a tool succeeds
- **THEN** its result SHALL be one JSON object with `ok: true`

### Requirement: A tool handler never throws

A tool handler SHALL NOT let an exception escape. On failure it SHALL return `isError: true` with text that
says what failed, which parameter was involved, and what was expected.

#### Scenario: An invalid parameter is reported, not raised

- **WHEN** a tool receives an invalid parameter
- **THEN** it SHALL return `isError: true` naming the parameter and the expected value
- **AND** no exception SHALL escape the handler

### Requirement: Every tool that talks to JATOS returns the JATOS fields

A tool that acts on one study of a JATOS server SHALL include `ok`, `study_id`, `study_uuid`, `run_url` and
`jatos_gui_url` in its response. When the study cannot be resolved the five keys SHALL still be present, with
null values beside `ok: false`. `get_jatos_status` and `list_jatos_studies` name no single study and are not
covered.

#### Scenario: A refusal still carries the five keys

- **WHEN** a JATOS tool is given a study identifier that does not resolve
- **THEN** its response SHALL contain `ok: false` and the keys `study_id`, `study_uuid`, `run_url`,
  `jatos_gui_url`

### Requirement: A side effect is gated by a precondition inside the handler

Every state-changing tool SHALL check its preconditions in the handler and SHALL return the standard error
response when they are unmet. Tool descriptions, prompts and project guidance SHALL NOT be the only thing
standing between a caller and a side effect. The deployment capability (`JATOS_ALLOW_DEPLOY`) and the
deletion capability (`JATOS_ALLOW_DELETE`) SHALL be read from the server's start-up environment, SHALL be
opened only by a human, and SHALL be independent: neither opens the other.

#### Scenario: A closed deployment gate refuses before any side effect

- **WHEN** `import_jatos_study` is called and `JATOS_ALLOW_DEPLOY` is not `1` or `true`
- **THEN** it SHALL refuse, naming the variable, before creating a `.jzip` and before any network request

#### Scenario: The deployment gate does not open deletion

- **WHEN** `JATOS_ALLOW_DEPLOY` is open and `JATOS_ALLOW_DELETE` is not
- **THEN** `delete_jatos_study` and `delete_jatos_component` SHALL refuse without any network request

### Requirement: The absence of an endpoint is never a gate

A safety property SHALL NOT rest on an operation being missing from the JATOS API. Where an operation must
not happen, this specification SHALL name the in-handler precondition or the policy that prevents it. An
endpoint inventory belongs to the server's version, and versions move.

#### Scenario: A guarantee cites a handler check or a policy

- **WHEN** this specification states that some remote effect cannot occur
- **THEN** it SHALL cite an in-handler precondition or a recorded policy
- **AND** it SHALL NOT cite the absence of an endpoint as the reason

### Requirement: Batch and session writes are excluded by policy

The toolset SHALL NOT offer a tool that creates, changes or deletes a batch, or that writes a batch session
or a group session. This is a policy: JATOS API 1.1.0 allows these operations, and the specification SHALL NOT describe them as
unavailable. A tool of this kind SHALL NOT be added without its own capability gate in the handler, an
explicit target id, and audit logging, and a session write SHALL be gated on its own.

#### Scenario: No tool writes a batch or a session

- **WHEN** the server's registered tools are listed
- **THEN** none SHALL issue POST, PATCH or DELETE to a batch, batch-session or group-session endpoint

### Requirement: A token need not enter the conversation and never reaches any output

A tool SHALL accept an omitted `token` and resolve it on the server side from `JATOS_CREDENTIALS_FILE` or
`JATOS_TOKEN`. A credential, whether passed or resolved, SHALL NOT appear in whole or in part in a tool
response, an error message, an audit record or a log line. An error MAY name the server entries a credential
source contains, and SHALL NOT quote a token, a prefix of one, or its length. The repository SHALL contain no
real token.

#### Scenario: A read-only tool works without a token in the call

- **WHEN** a read-only JATOS tool is called with `token` omitted and a credential source is configured
- **THEN** it SHALL resolve the credential and proceed
- **AND** the token SHALL NOT appear in the response or the audit log

#### Scenario: A lookup failure names servers, not secrets

- **WHEN** a credential source holds no entry for the requested server
- **THEN** the error SHALL list the server names the source does hold
- **AND** it SHALL NOT include a token or any fragment of one

### Requirement: Credential failures are distinguishable

Where a call fails for a reason involving credentials, the error SHALL say which it was: no credential source
configured; the source could not be read (named by path, never by content); the source has no entry for this
server; `JATOS_TOKEN` is set but `JATOS_URL` is not; `JATOS_URL` names another server; the server rejected the
credential; the server could not be reached. Whether a credential still works
SHALL be concluded from the server's answer and never from notes in the credential source.

#### Scenario: An unconfigured source differs from an empty lookup

- **WHEN** `token` is omitted and no credential source is configured
- **THEN** the error SHALL say so, and SHALL differ from the error given when a source lacks this server

#### Scenario: A missing JATOS_URL differs from a mismatch

- **WHEN** `JATOS_TOKEN` is set and cannot be used for the requested server
- **THEN** the error SHALL differ between `JATOS_URL` being unset and `JATOS_URL` naming another server

### Requirement: Loopback spellings name the same server

`localhost`, `127.0.0.1` and `::1` SHALL resolve to the same credential entry on the same port. A different
port is a different server, and no other host aliasing SHALL be attempted.

#### Scenario: Loopback spellings reach the same credential

- **WHEN** a source records a server as `127.0.0.1` and a call names it as `localhost` with the same port
- **THEN** the same entry SHALL be found
- **AND** a call naming a different port SHALL NOT match it

### Requirement: Token validity is not inferred from an administrator-only endpoint

A token SHALL be validated with `GET /jatos/api/v1/admin/token` together with `/studies/properties`. It SHALL
NOT be judged by `GET /jatos/api/v1/admin/status`, `HEAD /studies/{id}` or `/admin/logs/*`: these need the
ADMIN role, and JATOS answers a role failure with `401 INVALID_API_TOKEN`, which names a working token as
invalid.

#### Scenario: A user-role token is reported as valid

- **WHEN** `get_jatos_status` is called with a valid token that lacks the ADMIN role
- **THEN** it SHALL NOT report the token as invalid

### Requirement: An overwrite or a delete requires an explicit target

A tool that overwrites or deletes SHALL require the exact target identifier as a parameter and SHALL NOT act
on a target it inferred. Before any mutating request it SHALL read the server's current state, and if that
read fails it SHALL refuse. A study deletion SHALL go to `DELETE /jatos/api/v1/studies/{id}` (plural); the
singular path exists in no JATOS version. `import_jatos_study` SHALL NOT issue any DELETE.

#### Scenario: A failed pre-flight read fails closed

- **WHEN** the pre-flight read of the server's studies fails
- **THEN** the tool SHALL return `isError` and SHALL NOT issue a mutating request

#### Scenario: Import never deletes

- **WHEN** `import_jatos_study` updates an existing study
- **THEN** it SHALL issue no DELETE request of any kind

### Requirement: Remote state-changing calls are audit-logged

Every call that changes, or is refused from changing, remote state SHALL append one JSONL line (`ts`, `tool`,
`event`, `args`) to an audit file a human can review. Any argument whose key contains `token`
(case-insensitive) SHALL be written as `"***"`. A failure to write the audit line SHALL NOT change the outcome
of the call.

#### Scenario: A raw token never reaches the audit file

- **WHEN** a deployment or a deletion is logged
- **THEN** the token's value SHALL appear nowhere in the audit file

#### Scenario: An unwritable audit file does not block the tool

- **WHEN** the audit file cannot be written
- **THEN** the call SHALL complete exactly as it would have otherwise

### Requirement: A participant link is a study-code link for the batch described

A `run_url` SHALL have the form `{jatos_url}/publix/{studyCode}`, with the code obtained from
`GET /jatos/api/v1/studies/{id}/studyCodes` using an explicit worker `type` and, when the response describes a
particular batch, that batch's `batchId`. The response SHALL also carry `study_code`. A tool SHALL NOT build
the legacy `/publix/{id}/start?...` form, which JATOS rejects with HTTP 400. When no code can be obtained,
`run_url` SHALL be `null` and `run_url_error` SHALL give the reason.

#### Scenario: No legacy link is produced

- **WHEN** a study code cannot be obtained
- **THEN** `run_url` SHALL be `null` with a reason in `run_url_error`
- **AND** no `/publix/{id}/start` link SHALL be returned

### Requirement: Reading does not request a study code, and a deliberate null says so

A tool whose purpose is reading SHALL NOT request a study code unless the caller asks. Requesting one is a write:
JATOS stores a new study link when none exists for that batch and worker type. Where `run_url` is `null`
by design, `run_url_error` SHALL say the omission is deliberate and SHALL name the tool or parameter that
returns the link, without issuing a further request.

#### Scenario: Batch discovery explains its null link

- **WHEN** `list_jatos_batches` returns `run_url: null`
- **THEN** `run_url_error` SHALL say the omission is deliberate and SHALL name `get_jatos_study_url`

#### Scenario: A failure keeps its own message

- **WHEN** a link was requested and no code could be obtained
- **THEN** `run_url_error` SHALL describe that failure and SHALL NOT use the deliberate-omission text

### Requirement: Batches and their active worker types are discoverable

A read-only tool SHALL report, for a study, each batch's id and title and which worker types (Personal
Single, Personal Multiple, General Single, General Multiple, MTurk) are active on it, so that a caller can
tell which links a batch can produce. It SHALL NOT create, activate or deactivate anything.

#### Scenario: Worker types are listed per batch

- **WHEN** `list_jatos_batches` is called for a study with two batches
- **THEN** each batch SHALL be returned with its id, title and active worker types

### Requirement: Result selectors are sent singly and checked by the tool

A tool SHALL narrow results by sending the single most specific selector alone. JATOS treats the selectors
(`studyUuid`, `batchId`, `componentId`, `studyResultId`, `componentResultId`) as a de-duplicated union, so adding
one never narrows the answer. A tool SHALL itself verify any consistency it depends on, such as a batch belonging
to the named study, before the request.

#### Scenario: A batch of another study is refused

- **WHEN** a results tool is given a study and a `batch_id` that belongs to a different study
- **THEN** it SHALL refuse before requesting results

### Requirement: The running server's build is inspectable

A read-only resource `server://build` SHALL report a fingerprint of the contents of every `.py` module in the
server's package as loaded, the list of files it covers, and the declared package version. It SHALL be
computable without a version-control checkout, SHALL NOT change anything, and SHALL report the fingerprint as
unavailable instead of raising when a file cannot be read.

#### Scenario: A change in any module changes the fingerprint

- **WHEN** a module other than `server.py` is edited
- **THEN** the fingerprint recomputed from disk SHALL differ from the one the running server reports

### Requirement: The server works under the launch method its configuration uses

The server SHALL import and run when launched as a script (`python .../server.py`, no parent package) and
when imported as a package. Imports between the server's own modules SHALL work under both. At least one test
SHALL load the server from its file path and call a function whose body imports a sibling module; loading the
module alone SHALL NOT count as coverage.

#### Scenario: A script launch reaches a sibling module

- **WHEN** `server.py` is loaded from its file path with no parent package
- **THEN** a tool whose body imports a sibling module SHALL run without `ImportError`

### Requirement: Read-only context is a resource, and a workflow is a prompt

Read-only context that a person attaches SHALL be exposed as a resource with a documented URI scheme and mime
type (`jatos://`, `server://`), and a guided workflow SHALL be exposed as a prompt. A resource SHALL NOT
change remote or local state, and SHALL return an error payload instead of raising when its configuration is
missing. `jatos://studies` MAY read `JATOS_URL` and `JATOS_TOKEN` from the start-up environment, since a
resource takes no call-time arguments.

#### Scenario: A resource without configuration returns an error payload

- **WHEN** `jatos://studies` is read and `JATOS_URL` is not set
- **THEN** it SHALL return an error JSON payload and SHALL NOT raise

### Requirement: A results export accounts for every result the server has

`export_jatos_results` SHALL take the set of results from the archive's `metadata.json`, not from the data files
present. `result_count` SHALL count every result in scope, with or without data. Absences SHALL be reported
apart: `results_without_rows` (a data file, but no row came from it), `results_without_data_file` (no data file)
and `component_results_without_data_file`.

#### Scenario: A participant who left no data is counted and named

- **WHEN** the metadata lists four results and the archive holds a data file for one
- **THEN** `result_count` SHALL be 4 and `results_without_data_file` SHALL name the other three

#### Scenario: One component of a participant has no data

- **WHEN** a result has data for one component and none for another
- **THEN** `component_results_without_data_file` SHALL name the second, and `results_without_data_file` SHALL NOT name the result

### Requirement: Unusable result metadata is reported and never filtered on

The metadata SHALL count as available when it parses and has the expected structure, including when it lists no
result. When it is missing or damaged, exports SHALL report `metadata_unavailable: true`, and SHALL refuse,
writing nothing, if a `state` or `component_id` filter was given or if there is no data file either. A data file of a result
or component result the metadata does not list SHALL be reported by its result id in `results_not_in_metadata`.

#### Scenario: No result yet

- **WHEN** the metadata is readable and lists no result
- **THEN** the export SHALL succeed with `result_count: 0` and `metadata_unavailable: false`

#### Scenario: A filter cannot be applied

- **WHEN** the metadata is missing and `state` is given
- **THEN** the tool SHALL return `ok: false` and SHALL write no file

### Requirement: A component filter never widens the export

`export_jatos_results` SHALL verify that `component_id` belongs to the named study before requesting results,
SHALL NOT send it to JATOS, and SHALL apply it to the downloaded archive by its metadata.

#### Scenario: A component of another study is refused

- **WHEN** `component_id` is a component of a different study
- **THEN** the tool SHALL refuse before requesting results

#### Scenario: Only the named component's data is exported

- **WHEN** a study has two components with data and `component_id` names one
- **THEN** no row of the other component SHALL be in the CSV

### Requirement: Every results CSV has a companion that lists the results

Each successful `export_jatos_results` SHALL also write `<name>.results.csv` beside the CSV and return its path as
`results_csv`. It SHALL have one row per result in scope with the columns `jatos_result_id`, `worker_id`,
`studyState`, `row_count`, `data_status` (`data`, `no_rows` or `no_data_file`) and `list_complete`, and a header even when there is no
result. `list_complete` SHALL be `false` when the metadata is unavailable or does not list a result that has data.
The main CSV SHALL NOT gain rows for results without data. A failure to write either file SHALL NOT be reported as success,
and an existing companion path that holds some other file SHALL NOT be overwritten.

#### Scenario: The file itself shows who left no data

- **WHEN** one of two results has no data file
- **THEN** the companion SHALL hold two rows and mark that one `no_data_file`, and the main CSV SHALL hold only the other's rows

### Requirement: A deployment log line names the study

Every line `import_jatos_study` writes after reading the source SHALL carry `study_uuid`. The `deployed` and
`updated-in-place` lines SHALL also carry `study_id`, for a fresh import too; it SHALL be null when JATOS gave
none. A refusal concerning a study found on the server under that uuid SHALL carry its `study_id`.

#### Scenario: A fresh deployment can be traced to its study

- **WHEN** a study is imported for the first time
- **THEN** the `deployed` line SHALL carry the study uuid and the id JATOS assigned

#### Scenario: A refused update names its target

- **WHEN** an update is refused because `overwrite_study_id` was not given
- **THEN** the log line SHALL carry the study uuid and the online study's id

### Requirement: The results CSV has a fixed format

`export_jatos_results` SHALL write its main CSV as UTF-8 without a byte order mark, comma-separated, with every
field double-quoted, a header row first and one row per logged record. The header SHALL be the union of the
variable names of all exported records, and a record that lacks a variable SHALL leave that cell blank. The
response SHALL carry the written path, the row count and the columns.

#### Scenario: Records with different variables share one table

- **WHEN** one record has `word` and another has `rt` instead
- **THEN** the header SHALL contain both, and each row SHALL leave the variable it lacks blank

### Requirement: Every exported row names its result, worker and state

Each row of the main CSV SHALL begin with `jatos_result_id`, `worker_id` and `studyState`, ahead of all other
columns, taken from the archive's own `metadata.json`. Results of every state SHALL be exported unless the caller
gives `state`, in which case only results in that state SHALL be exported.

#### Scenario: Unfinished results are exported by default

- **WHEN** a study has `FINISHED` and `STARTED` results with data and no `state` is given
- **THEN** the rows of both SHALL be in the CSV, each with its own `studyState`

### Requirement: Results are counted by state before a download

`list_jatos_results` SHALL report the number of results, their count per study-result state and the number of
workers without downloading result data, so that a caller can decide what to export.

#### Scenario: Two finished and one started

- **WHEN** a study has two `FINISHED` results and one `STARTED`
- **THEN** `result_total` SHALL be 3 and `by_state` SHALL be `{"FINISHED": 2, "STARTED": 1}`

### Requirement: Finished and unfinished result data are both read

Parsing SHALL accept a data file that is one JSON document (`{"data": [...], "context": {...}}` or an array) and one
that is an array never closed, with one record per line, which OSWeb leaves when the participant does not reach the
end of the study. A result SHALL NOT be treated as partial or left out because of its shape or its state: a
participant can answer everything and close the window without finishing.

#### Scenario: An array that was never closed

- **WHEN** a data file opens with `[{`, each line ends in a comma and there is no closing `]`
- **THEN** every record SHALL be exported and `unparsed_lines` SHALL be 0

### Requirement: Lines that cannot be read are counted, not dropped in silence

`export_jatos_results` SHALL report in `unparsed_lines` how many lines could not be parsed, including when that is
0, and SHALL still write the records that could. A line holding only `[` or `]` is the shell of an array and SHALL
NOT be counted.

#### Scenario: One damaged line

- **WHEN** one line of a data file is damaged and the others are not
- **THEN** the export SHALL succeed with the other records and `unparsed_lines` SHALL be 1

### Requirement: The context of a result is exported, and its absence is not a fault

When a result carries a `context` object, each of its rows SHALL gain a column per value, with nested keys joined by
an underscore (`screen.width` becomes `screen_width`), unless the caller sets `include_context` to false. Only a
result that reached the end of the study has a context, so a result without one SHALL be exported with those cells
blank and without a warning.

#### Scenario: One result has a context and one does not

- **WHEN** a finished result has `screen.width` and an unfinished result has no context
- **THEN** the rows of both SHALL be exported, with `screen_width` blank for the unfinished one

### Requirement: A failed request reports what JATOS answered

When JATOS answers a request with an error status, the tool's error SHALL contain the status code and the response
body, because JATOS puts the cause in the body. A body longer than 800 characters SHALL be cut, and the text SHALL
say so. A failure without a response, such as a refused connection, SHALL be reported with its own message.

#### Scenario: The cause is in the body

- **WHEN** JATOS answers 500 with a body that contains `IO_ERROR`
- **THEN** the error SHALL contain both `500` and `IO_ERROR`

### Requirement: Server addresses and replies are accepted in the forms JATOS users meet

A tool SHALL accept a server address with trailing slashes or a final `/jatos` segment and SHALL request the same
endpoint as without them; it SHALL NOT alter any other path. After an import it SHALL read the study's `id` and
`uuid` from under `data`, as API 1.1.0 sends them, or from the top level, as older versions do. A study code SHALL
be read from `{"data": [code]}`, a bare list or a bare string.

#### Scenario: The address was copied from the browser

- **WHEN** a tool is given `http://127.0.0.1:9000/jatos/`
- **THEN** its requests SHALL go to `http://127.0.0.1:9000/jatos/api/v1/...`

#### Scenario: An import reply without an envelope

- **WHEN** the import is answered with `{"id": 5, "uuid": "..."}`
- **THEN** `study_id` SHALL be 5

### Requirement: An environment token is sent only to the server it belongs to

A token resolved from `JATOS_TOKEN` SHALL be used only when the requested `url` names the same server as
`JATOS_URL`, compared by the same rules as an entry of the credentials file. When `JATOS_URL` is unset or names
another server, the call SHALL be refused before any network request. This SHALL hold whether or not
`JATOS_CREDENTIALS_FILE` is set. The `url` of a call comes from an agent, so it SHALL NOT by itself decide
where a credential goes.

#### Scenario: The environment token reaches its own server

- **WHEN** `token` is omitted, no credentials-file entry matches, and `url` names the same server as `JATOS_URL`
- **THEN** the call SHALL proceed with `JATOS_TOKEN`

#### Scenario: Another server never receives the environment token

- **WHEN** `token` is omitted, no credentials-file entry matches, and `url` names a server other than `JATOS_URL`
- **THEN** the call SHALL be refused and no network request SHALL be made

#### Scenario: An environment token without a server is not used

- **WHEN** `token` is omitted, `JATOS_TOKEN` is set, and `JATOS_URL` is not set
- **THEN** the call SHALL be refused without any network request, and the error SHALL name `JATOS_URL`

### Requirement: A script variable never replaces a JATOS column

When a logged variable or a context value is named `jatos_result_id`, `worker_id` or `studyState`, the main CSV SHALL
keep JATOS's value in that column and SHALL write the script's value to a column named `script_<name>`, prefixed again
while another variable has that name. The response SHALL map each such name to its new column in `renamed_columns`,
which SHALL be empty when no name clashes.

#### Scenario: The script logged its own worker_id

- **WHEN** a record holds `worker_id: "P01"` and the metadata gives worker 1001
- **THEN** the row SHALL have `worker_id` 1001 and `script_worker_id` P01, and `renamed_columns` SHALL be `{"worker_id": "script_worker_id"}`

#### Scenario: The metadata is unavailable

- **WHEN** the metadata is missing and a record holds `worker_id`
- **THEN** the `worker_id` cell SHALL be blank and the script's value SHALL be in `script_worker_id`
