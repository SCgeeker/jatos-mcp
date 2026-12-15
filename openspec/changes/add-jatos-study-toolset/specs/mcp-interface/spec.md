# mcp-interface (delta — add-jatos-study-toolset)

## ADDED Requirements

### Requirement: Tool names are verb_noun from an allowed verb set

Every MCP tool SHALL be named `<verb>_<noun>` in snake_case, verb first. The verb SHALL be one of `open`,
`list`, `get`, `set`, `save`, `build`, `run`, `check`, `import`, `export`, `delete`. A new verb SHALL NOT be
used before it is added to this requirement. The rule covers tools only: a resource is named by its URI and a
prompt by its own name.

**Source:** `mcp-interface` "Tool naming is verb_noun from the allowed verb set". Differs: `delete` was added
for `delete_jatos_study` and `delete_jatos_component` (owner's ruling, 2026-12-15; design D13).

#### Scenario: Every registered tool uses an allowed verb

- **WHEN** the server's registered tools are listed
- **THEN** each name SHALL start with one of the allowed verbs followed by `_`

### Requirement: A successful call returns one structured object

A successful tool call SHALL return a single JSON object carrying `ok: true` and its structured result as
top-level keys. A tool whose outcome can be said in one line SHALL say it in `summary`. The MCP SDK wraps this
object as the call's text content; a handler SHALL NOT build a second envelope around it.

**Source:** `mcp-interface` "Success response shape". Differs: that requirement words the shape as
`{content:[{type:"text",text}], data:{}}`. The JATOS tools carried over from `opensesame-osweb-mcp` return a
flat object, and the tools added here follow them; this requirement records the shape as it is.

#### Scenario: A success is one object with ok

- **WHEN** a tool succeeds
- **THEN** its result SHALL be one JSON object with `ok: true`

### Requirement: A tool handler never throws

A tool handler SHALL NOT let an exception escape. On failure it SHALL return `isError: true` with text that
says what failed, which parameter was involved, and what was expected.

**Source:** `mcp-interface` "Error response shape — never throw".

#### Scenario: An invalid parameter is reported, not raised

- **WHEN** a tool receives an invalid parameter
- **THEN** it SHALL return `isError: true` naming the parameter and the expected value
- **AND** no exception SHALL escape the handler

### Requirement: Every tool that talks to JATOS returns the JATOS fields

A tool that contacts a JATOS server SHALL include `ok`, `study_id`, `study_uuid`, `run_url` and
`jatos_gui_url` in its response. When the study cannot be resolved the five keys SHALL still be present, with
null values beside `ok: false`.

**Source:** `mcp-interface` "JATOS tool response fields" and "JATOS results tools carry the JATOS response
fields".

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

**Source:** `mcp-interface` "Side-effecting tools are gated by deterministic server-side preconditions".
Differs: the separate deletion capability is this toolset's (design D13).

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

**Source:** `mcp-interface` "The absence of an endpoint is never a gate".

#### Scenario: A guarantee cites a handler check or a policy

- **WHEN** this specification states that some remote effect cannot occur
- **THEN** it SHALL cite an in-handler precondition or a recorded policy
- **AND** it SHALL NOT cite the absence of an endpoint as the reason

### Requirement: Batch and session writes are excluded by policy

The toolset SHALL NOT offer a tool that creates, changes or deletes a batch, or that writes a batch session
or a group session. This is a policy. JATOS API 1.1.0 allows these operations to a `USER`-role token, so the
specification SHALL NOT describe them as unavailable. A tool of this kind, if ever proposed, SHALL NOT be
added without its own capability gate in the handler, an explicit target id, and audit logging; a session
write SHALL be gated on its own, because it reaches participants who are already running.

**Source:** `mcp-interface` "Batch mutation is excluded by policy, not by the API surface"; see also
`jatos-study` "Batch, batch-session and group-session state is read-only".

#### Scenario: No tool writes a batch or a session

- **WHEN** the server's registered tools are listed
- **THEN** none SHALL issue POST, PATCH or DELETE to a batch, batch-session or group-session endpoint

### Requirement: A token need not enter the conversation and never reaches any output

A tool SHALL accept an omitted `token` and resolve it on the server side from `JATOS_CREDENTIALS_FILE` or
`JATOS_TOKEN`. A credential, whether passed or resolved, SHALL NOT appear in whole or in part in a tool
response, an error message, an audit record or a log line. An error MAY name the server entries a credential
source contains, and SHALL NOT quote a token, a prefix of one, or its length. The repository SHALL contain no
real token.

**Source:** `mcp-interface` "Credentials are runtime-supplied and never agent-readable" and "A resolved
credential never reaches any output". Differs: in `opensesame-osweb-mcp` only read-only tools resolve a
credential. Here `import_jatos_study` and the delete tools resolve one as well (owner's ruling, 2026-12-15),
always after their capability gate, which a resolved credential never replaces.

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
server; the server rejected the credential; the server could not be reached. Whether a credential still works
SHALL be concluded from the server's answer and never from notes in the credential source. `localhost`,
`127.0.0.1` and `::1` SHALL resolve to the same entry on the same port; a different port is a different
server, and no other host aliasing SHALL be attempted.

**Source:** `mcp-interface` "Credential resolution failures are distinguishable".

#### Scenario: An unconfigured source differs from an empty lookup

- **WHEN** `token` is omitted and no credential source is configured
- **THEN** the error SHALL say so, and SHALL differ from the error given when a source lacks this server

#### Scenario: Loopback spellings reach the same credential

- **WHEN** a source records a server as `127.0.0.1` and a call names it as `localhost` with the same port
- **THEN** the same entry SHALL be found
- **AND** a call naming a different port SHALL NOT match it

### Requirement: Token validity is not inferred from an administrator-only endpoint

A token SHALL be validated with `GET /jatos/api/v1/admin/token` together with `/studies/properties`. It SHALL
NOT be judged by `GET /jatos/api/v1/admin/status`, `HEAD /studies/{id}` or `/admin/logs/*`: these need the
ADMIN role, and JATOS answers a role failure with `401 INVALID_API_TOKEN`, which names a working token as
invalid.

**Source:** `mcp-interface` "JATOS REST quirks honored at the pinned API version".

#### Scenario: A user-role token is reported as valid

- **WHEN** `get_jatos_status` is called with a valid token that lacks the ADMIN role
- **THEN** it SHALL NOT report the token as invalid

### Requirement: An overwrite or a delete requires an explicit target

A tool that overwrites or deletes SHALL require the exact target identifier as a parameter and SHALL NOT act
on a target it inferred. Before any mutating request it SHALL read the server's current state, and if that
read fails it SHALL refuse. A study deletion SHALL go to `DELETE /jatos/api/v1/studies/{id}` (plural); the
singular path exists in no JATOS version. `import_jatos_study` SHALL NOT issue any DELETE.

**Source:** `mcp-interface` "Deletes require an explicit, non-inferred target" and "Study deletion uses the
plural studies endpoint". Differs: this toolset has delete tools, limited to a study or component with no
results (`jatos-study` "Only a study or component without results can be deleted").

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

**Source:** `mcp-interface` "Remote state-changing calls are audit-logged" and "An authorized in-place update
is audit-logged with what it kept". Differs: the record also carries `credential_from` (argument, file, env
or none) and the delete tools' events.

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

**Source:** `mcp-interface` "Participant run_url is a study-code link".

#### Scenario: No legacy link is produced

- **WHEN** a study code cannot be obtained
- **THEN** `run_url` SHALL be `null` with a reason in `run_url_error`
- **AND** no `/publix/{id}/start` link SHALL be returned

### Requirement: Reading does not request a study code, and a deliberate null says so

Requesting a study code is a write: JATOS stores a new study link when none exists for that batch and worker
type. A tool whose purpose is reading SHALL NOT request one unless the caller asks. Where `run_url` is `null`
by design, `run_url_error` SHALL say the omission is deliberate and SHALL name the tool or parameter that
returns the link, without issuing a further request.

**Source:** `mcp-interface` "Batches and their active worker types are discoverable" and "A deliberately
absent run_url says so". Differs: here the rule also covers `list_jatos_results` and `export_jatos_results`,
which take `with_run_url` (default false).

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

**Source:** `mcp-interface` "Batches and their active worker types are discoverable".

#### Scenario: Worker types are listed per batch

- **WHEN** `list_jatos_batches` is called for a study with two batches
- **THEN** each batch SHALL be returned with its id, title and active worker types

### Requirement: Result selectors are sent singly and checked by the tool

JATOS treats the result selectors (`studyUuid`, `batchId`, `componentId`, `studyResultId`,
`componentResultId`) as a de-duplicated union, so adding one never narrows the answer. A tool SHALL narrow by
sending the single most specific selector alone, and SHALL itself verify any consistency it depends on, such
as a batch belonging to the named study, before the request.

**Source:** `mcp-interface` "JATOS result selectors are unioned, not intersected".

#### Scenario: A batch of another study is refused

- **WHEN** a results tool is given a study and a `batch_id` that belongs to a different study
- **THEN** it SHALL refuse before requesting results

### Requirement: The running server's build is inspectable

A read-only resource `server://build` SHALL report a fingerprint of the contents of every `.py` module in the
server's package as loaded, the list of files it covers, and the declared package version. It SHALL be
computable without a version-control checkout, SHALL NOT change anything, and SHALL report the fingerprint as
unavailable instead of raising when a file cannot be read.

**Source:** `mcp-interface` "The running server's build is inspectable".

#### Scenario: A change in any module changes the fingerprint

- **WHEN** a module other than `server.py` is edited
- **THEN** the fingerprint recomputed from disk SHALL differ from the one the running server reports

### Requirement: The server works under the launch method its configuration uses

The server SHALL import and run when launched as a script (`python .../server.py`, no parent package) and
when imported as a package. Imports between the server's own modules SHALL work under both. At least one test
SHALL load the server from its file path and call a function whose body imports a sibling module; loading the
module alone SHALL NOT count as coverage.

**Source:** `mcp-interface` "The server runs under the launch method its own configuration uses".

#### Scenario: A script launch reaches a sibling module

- **WHEN** `server.py` is loaded from its file path with no parent package
- **THEN** a tool whose body imports a sibling module SHALL run without `ImportError`

### Requirement: Read-only context is a resource, and a workflow is a prompt

Read-only context that a person attaches SHALL be exposed as a resource with a documented URI scheme and mime
type (`jatos://`, `server://`), and a guided workflow SHALL be exposed as a prompt. A resource SHALL NOT
change remote or local state, and SHALL return an error payload instead of raising when its configuration is
missing. `jatos://studies` MAY read `JATOS_URL` and `JATOS_TOKEN` from the start-up environment, since a
resource takes no call-time arguments.

**Source:** `mcp-interface` "Read-only context is exposed as Resources", "Resource URIs use a documented
scheme and mime type", "Guided workflows are exposed as Prompts", "A results-download workflow is exposed as
a Prompt".

#### Scenario: A resource without configuration returns an error payload

- **WHEN** `jatos://studies` is read and `JATOS_URL` is not set
- **THEN** it SHALL return an error JSON payload and SHALL NOT raise
