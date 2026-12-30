# jatos-study Specification

## Purpose
Defines what the toolset does with a JATOS study whatever tool authored it: the study source directory, identity,
adoption of native exports, packaging, static checks, deployment, deletion and the retrieval of results.

## Requirements

### Requirement: The toolset is script-type agnostic and stops at the deployment layer

The toolset SHALL operate on any JATOS study regardless of how its components were authored, and SHALL
limit itself to four capabilities: packaging a study, checking it statically, deploying it to JATOS, and
retrieving its results.

The toolset SHALL NOT generate study scripts and SHALL NOT execute a study to test its task logic.

#### Scenario: No tool depends on an authoring framework

- WHEN the package's declared dependencies are inspected
- THEN they SHALL NOT include `opensesame-core`, `opensesame-extension-osweb`, or any other authoring framework

#### Scenario: No tool runs a study

- WHEN the toolset's tool list is inspected
- THEN no tool SHALL launch a browser or execute a component's script

### Requirement: A study source directory is an unpacked JATOS study archive

A **study source directory** SHALL consist of exactly one JAS file (`*.jas`, JSON, schema `"version": "3"`)
and exactly one study assets directory, normally named after the JAS file's `data.dirName`. This is the layout
a `.jzip` has when unpacked.

#### Scenario: An official example is a valid source directory

- WHEN an official JATOS example archive is unpacked into an empty directory
- THEN that directory SHALL be accepted as a study source directory without modification

#### Scenario: Two JAS files are rejected

- WHEN a directory contains more than one `*.jas` file
- THEN `check_jatos_study` SHALL report an error naming both files

### Requirement: A single assets directory with another name is packaged under dirName

When the only directory in a study source has a name other than `data.dirName`, the source SHALL still be
valid: `check_jatos_study` SHALL warn and `build_jatos_study` SHALL package the directory under
`data.dirName`.

#### Scenario: A differently named single assets directory is a warning

- WHEN the JAS file's `data.dirName` is `abc` and the only subdirectory is named `xyz`
- THEN `check_jatos_study` SHALL report a warning stating both names, and no error
- AND `build_jatos_study` SHALL write the assets under `abc/` in the archive

### Requirement: Study and component identity is carried by the source, never generated at packaging

The JAS file SHALL carry a `data.uuid` for the study and a `uuid` for every entry of `data.componentList`,
and component uuids SHALL be distinct within a study. `build_jatos_study` and `import_jatos_study` SHALL NOT
generate a missing identity while packaging or deploying. The only exception is adoption (below), which creates
a missing identity once and writes it into the source directory, where it stays.

#### Scenario: Import refuses a study without identity before any request

- WHEN `import_jatos_study` is given a source directory whose JAS file has no `data.uuid`
- THEN it SHALL refuse without sending any network request
- AND the refusal SHALL name the missing field and the file it belongs in

#### Scenario: A component without uuid is an error

- WHEN one entry of `data.componentList` has no `uuid`
- THEN `check_jatos_study` SHALL report an error naming that component's title

#### Scenario: Duplicate component uuids are an error

- WHEN two entries of `data.componentList` share a `uuid`
- THEN `check_jatos_study` SHALL report an error naming both components

### Requirement: A native export is adopted into the source, which keeps identity and study input

`build_jatos_study` SHALL accept an explicit `adopt_from` argument naming a native export (a `.jzip` or a
directory, with or without a JAS file) and SHALL merge it into the study source directory. The export
supplies the assets and, per component, `htmlFilePath`, `title` and the component input. The source keeps
every study property and, per component, the `uuid`, `active`, `reloadable` and `comments`. The source SHALL
be changed only if the merged study has no errors.

#### Scenario: A re-export keeps the study's identity

- WHEN the source holds study uuid S and component uuid C, and an export with fresh uuids is adopted
- THEN the source SHALL still hold S and C
- AND its assets and component pages SHALL be those of the export

#### Scenario: Study input survives adoption

- WHEN the source's study input is `{"conditions":["a","b"]}` and the export's is null
- THEN after adoption the source's study input SHALL be `{"conditions":["a","b"]}`

### Requirement: Adoption pairs components by position or by an explicit mapping

Adoption SHALL pair the export's components with the source's by position. When the counts differ but the
export's count equals the number of the source's active components, they SHALL pair with the active ones in
order. Otherwise adoption SHALL be refused unless the caller supplies an explicit mapping.

#### Scenario: A changed component count needs a mapping

- WHEN the export has two components and the source has one, and no mapping is given
- THEN adoption SHALL be refused and the source SHALL be unchanged

### Requirement: Adoption creates a missing study file once

When the source directory has no JAS file, adoption SHALL create it once, from the export's JAS file with any
missing uuid filled in, or for an export without a JAS file from the components the caller names (or its only
HTML file). Identity created this way is written to the source and SHALL NOT be regenerated later.

#### Scenario: An OSWeb export gets a component uuid once

- WHEN an export without a component uuid is adopted into an empty directory and then a later export is adopted
- THEN the first adoption SHALL write a component uuid into the source
- AND the second adoption SHALL keep that uuid while taking the new `htmlFilePath`

### Requirement: The first adoption of an online study is seeded from its JATOS export

When the study is already on a JATOS server, the first adoption SHALL accept `seed_from`: the study's JATOS
export (`export_jatos_study`, a read-only `GET /jatos/api/v1/studies/{id}`). The source SHALL then start as that
export, with the online study uuid, component uuids, study input and batches, and the native export SHALL be
merged into it like any later adoption. Without a seed, the first adoption's response SHALL say that an already
online study needs one.

#### Scenario: A seeded first adoption keeps the online component

- WHEN the online study has component uuid C and an OSWeb export without component uuid is adopted with
  `seed_from` set to the study's JATOS export
- THEN the source SHALL hold component uuid C with the export's `htmlFilePath`
- AND the source's study input SHALL be the online one

### Requirement: The source owns the study input, and a difference with the server is shown before import

`check_jatos_study_input` SHALL compare the study input on the server with the source's, ignoring
`jatos_mcp_build_id` and treating `null`, `""` and `{}` as empty, and SHALL only send GET requests. When they
differ it SHALL list the difference and SHALL leave the source unchanged unless `write_back` is set, in which
case it SHALL copy the server's value (without the build identifier) into the source's JAS file.

#### Scenario: An online edit is reported

- WHEN the server's study input is `{"n":5}` and the source's is `{"n":3}`
- THEN the result SHALL report `same: false` and list `n` as changed
- AND the source SHALL be unchanged

#### Scenario: Write-back makes them equal

- WHEN the same comparison runs with `write_back` set, and then runs again without it
- THEN the second run SHALL report `same: true`

### Requirement: Packaging is deterministic and changes nothing but the build identifier

`build_jatos_study` SHALL produce a `.jzip` from a study source directory. Packaging the same source twice
SHALL yield byte-identical archives. Apart from the build identifier defined below, the packaged JAS file and
assets SHALL equal the source.

A packaging step that silently rewrote a study would put this toolset back in the business of knowing about
script types. Determinism lets a deployment record state exactly which content went out.

#### Scenario: Repeated packaging is byte-identical

- WHEN `build_jatos_study` runs twice on an unchanged source directory
- THEN the two archives SHALL have the same SHA-256

#### Scenario: Unpack and repack preserves content

- WHEN an archive is unpacked, packaged with `build_jatos_study`, and unpacked again
- THEN every asset file SHALL be byte-identical to the original
- AND the JAS files SHALL differ only in the build identifier

### Requirement: Every package carries a build identifier the study can read

`build_jatos_study` SHALL compute a build identifier from the content of the JAS file and the assets, and
SHALL make it available to the running study under the reserved study-input key `jatos_mcp_build_id`. The
tool response SHALL return the same identifier. `check_jatos_study` SHALL warn when no asset refers to the key.

#### Scenario: The identifier changes with content

- WHEN one asset file changes by one byte
- THEN the build identifier SHALL change

#### Scenario: A study that never reads the identifier draws a warning

- WHEN no file in the assets directory contains `jatos_mcp_build_id`
- THEN `check_jatos_study` SHALL report a warning, not an error

### Requirement: The build identifier is written without rewriting the study input

The identifier SHALL be written into the study input under the alias the JAS file already uses
(`studyInput`, or `jsonData` in older exports). When the existing study input is JSON text that is not an
object, `build_jatos_study` SHALL refuse and say so, rather than rewrite the study's input. The identifier
SHALL be computed with any earlier identifier removed, so packaging an unpacked package yields the same
identifier.

#### Scenario: A study input that is not an object is refused

- WHEN the JAS file's study input is the JSON text `[1,2,3]`
- THEN `build_jatos_study` SHALL refuse without writing an archive
- AND the refusal SHALL name `jatos_mcp_build_id`

#### Scenario: Repacking a package keeps its identifier

- WHEN an archive built by `build_jatos_study` is unpacked and packaged again
- THEN the build identifier and the archive's SHA-256 SHALL be unchanged

### Requirement: Static checks separate what JATOS rejects from what cannot be seen statically

`check_jatos_study` SHALL return `errors` and `warnings` as separate lists, and SHALL report `ok: true`
exactly when `errors` is empty.

#### Scenario: Official examples pass without errors

- WHEN `check_jatos_study` runs on an unpacked official example study
- THEN `errors` SHALL be empty

### Requirement: Errors cover what the JATOS importer rejects

`check_jatos_study` SHALL report as errors: a JAS file that is missing, duplicated or unparseable; a failure
of a rule the JATOS importer itself applies (supported `version`; titles present, at most 255 characters and
free of HTML; a valid `dirName`; `htmlFilePath` matching JATOS's path pattern; study, component and batch
input that is JSON text; known worker types); and identity that is missing or duplicated.

#### Scenario: An unsupported version is an error

- WHEN the JAS file's `version` is one the JATOS importer does not accept
- THEN `errors` SHALL report it and `ok` SHALL be `false`

### Requirement: Errors cover a layout that would arrive broken

`check_jatos_study` SHALL report as errors: a component's `htmlFilePath` that does not exist inside the assets
directory or resolves outside it; no directory named `data.dirName` while the top level does not hold exactly
one directory; more than one top-level directory; a symbolic link in the assets.

#### Scenario: A missing component file is an error

- WHEN a component's `htmlFilePath` names a file absent from the assets directory
- THEN `errors` SHALL name the component and the missing path

#### Scenario: A path escaping the assets directory is an error

- WHEN a component's `htmlFilePath` is `../other/index.html`
- THEN `errors` SHALL report it and `ok` SHALL be `false`

### Requirement: Wiring that a static scan cannot settle is a warning

Warnings SHALL cover `jatos.js` wiring that a static scan cannot settle: a component's HTML does not load
`jatos.js` by a script element and no asset loads it at run time; no asset calls a function that submits result
data or uploads a result file; no asset calls a function that ends the study or starts another component; an
asset is loaded by absolute path or plain `http://`; the JATOS library is loaded by a path that goes up a
level (`../jatos.js`).

#### Scenario: A parent path to the library is a warning

- WHEN a component's HTML loads `../jatos.js`
- THEN `warnings` SHALL name that file and say to write `jatos.js`

#### Scenario: Missing wiring is a warning

- WHEN a component's HTML contains no reference to `jatos.js`
- THEN `warnings` SHALL name that component and `ok` SHALL remain `true`

### Requirement: Working wiring of official examples is not warned about

The scan SHALL NOT warn about wiring that official JATOS examples use and that works: `jatos.js` loaded at run
time (a string literal naming it, such as `jQuery.getScript("jatos.js")`); calls through a variable assigned
from `jatos` or `window.jatos`; and JATOS's own absolute path `/assets/javascripts/jatos.js`.

#### Scenario: Runtime-loaded jatos.js is not warned about

- WHEN a component's HTML has no script element for `jatos.js` and an asset calls `jQuery.getScript("jatos.js")`
- THEN `warnings` SHALL NOT contain a missing-`jatos.js` warning for that component

#### Scenario: Calls through an alias count

- WHEN an asset assigns `api = window.jatos` and calls `api.submitResultData(...)` and `api.endStudy()`
- THEN `warnings` SHALL NOT report missing submit or end calls

### Requirement: Deployment keeps every gate of the OpenSesame client

`import_jatos_study` SHALL enforce, with the same order and fail-closed behaviour as
`opensesame-osweb-mcp`'s `jatos_import_study`: the human-opened deployment capability gate; the identity
gate; the overwrite gate requiring an explicit `overwrite_study_id` that matches the server's study of the
same uuid; refusal of a locked study before import; a second explicit confirmation for a large content
change. Overwriting an existing study SHALL be an in-place update and SHALL NOT issue a DELETE.

#### Scenario: A closed deployment gate refuses before packaging

- WHEN `JATOS_ALLOW_DEPLOY` is not `1` or `true` in the server's start-up environment
- THEN `import_jatos_study` SHALL refuse without creating a `.jzip` and without any network request

#### Scenario: An existing study is not overwritten without an explicit target

- WHEN the server already holds a study with the source's uuid and `overwrite_study_id` is not given
- THEN `import_jatos_study` SHALL refuse and SHALL state the existing study's id

### Requirement: Deployment may resolve an omitted token, after its gates

`import_jatos_study` SHALL resolve an omitted token only after the capability gate and the converted-source gate.
It MAY do so from `JATOS_CREDENTIALS_FILE` / `JATOS_TOKEN`, as the read-only tools do, so that a token need not
enter the conversation (ruled by csc, 2026-12-15; the OpenSesame client does not). A resolved token SHALL never
stand in for `JATOS_ALLOW_DEPLOY`, and an unresolvable token SHALL be refused before any network request.

#### Scenario: A resolved token does not open the gate

- WHEN `JATOS_ALLOW_DEPLOY` is unset and a token is available in the environment
- THEN `import_jatos_study` SHALL refuse without any network request

### Requirement: Deployment accepts only a converted study source

`import_jatos_study` SHALL take a study source directory and SHALL refuse, before any network request,
an input that is a file (a `.jzip` or other archive) or a directory for which `check_jatos_study` reports
an error. The refusal SHALL say how to convert the export: adopt it into a long-lived source with
`build_jatos_study(adopt_from=...)`, seeded from the study's JATOS export when the study is already online.

#### Scenario: An archive is refused with conversion help

- WHEN `import_jatos_study` is given the path of a `.jzip`
- THEN it SHALL refuse without any network request
- AND the refusal SHALL name `build_jatos_study` and `adopt_from`

#### Scenario: A source with check errors is refused

- WHEN the source's `.jas` lacks a component uuid
- THEN `import_jatos_study` SHALL refuse without any network request and list the errors

### Requirement: A new uuid under a title already in use needs confirmation

`import_jatos_study` SHALL refuse, unless `confirm_new_study` is true, when the source's uuid is not on the
server but a study with the same title is.

#### Scenario: A new uuid under an existing title is refused

- WHEN no study on the server has the source's uuid and one has the same title
- THEN `import_jatos_study` SHALL refuse without any write request and name that study
- AND with `confirm_new_study` true it SHALL create a new study

### Requirement: An in-place update pairs components by uuid and protects running components

When the study exists, `import_jatos_study` SHALL pair source and online components by uuid and SHALL
report which are matched, added, and deactivated. Settings maintained on the server SHALL be preserved for
the study and for **every** matched component. An update that would deactivate a component that is active
online SHALL be refused unless `confirm_content_change` is true; the refusal SHALL name the component.

#### Scenario: A multi-component study updates in place

- WHEN a two-component source is imported over the same two components
- THEN both component ids SHALL be unchanged and both SHALL stay active

#### Scenario: Deactivating an active component needs confirmation

- WHEN the server has an active component whose uuid is not in the source
- THEN the update SHALL be refused without any write request and SHALL name that component
- AND with `confirm_content_change` true the component SHALL become inactive, not deleted

### Requirement: The content-magnitude confirmation uses measures any script type has

The content-magnitude confirmation SHALL use measures that exist for any script type: the title, the number
of active components, and the total size of the assets. It SHALL be skipped when the online build identifier
equals the local one. Adding a component SHALL NOT by itself need a confirmation.

#### Scenario: Identical content needs no confirmation

- WHEN the online study input carries the local build identifier
- THEN `content_check` SHALL be `identical` and no content confirmation SHALL be required

### Requirement: An update never replaces a differing study input silently

Before writing, `import_jatos_study` SHALL compare the server's study input with the source's (ignoring the
reserved build identifier). When they differ it SHALL refuse unless `confirm_study_input_change` is true,
and the refusal SHALL list the differing keys and name `check_jatos_study_input(write_back=True)` as the way
to keep the server's value. The study input SHALL NOT be among the settings carried over from the server.

#### Scenario: An online edit blocks the update

- WHEN the server's study input has a key the source lacks
- THEN the update SHALL be refused without any write request and the server's value SHALL be unchanged

#### Scenario: The source wins when confirmed

- WHEN the same update is repeated with `confirm_study_input_change` true
- THEN the online study input SHALL equal the source's plus the build identifier

### Requirement: Results can be retrieved without assuming their format

`export_jatos_result_files` SHALL write every component result's data and every uploaded result file
unchanged, in the layout of the JATOS results archive, and SHALL write an index with one row per component
result naming the study result, worker, state, batch and the **component** (id, uuid, title).

#### Scenario: Data that is not JSON is preserved

- WHEN a component result's data is CSV text
- THEN the written `data.txt` SHALL be byte-identical to it

#### Scenario: Uploaded files are retrieved

- WHEN a component result has an uploaded file
- THEN that file SHALL be written under the result's `files/` directory and listed in the index

#### Scenario: Every result names its component

- WHEN the archive holds results of two components
- THEN each index row SHALL carry the component id and uuid of its result

### Requirement: Result file export is checked before it writes

`export_jatos_result_files` SHALL verify batch ownership as `export_jatos_results` does, SHALL refuse an
archive with an entry that would be written outside the output directory, and SHALL report component results
listed in the metadata for which the archive holds no content.

#### Scenario: A result without content is reported

- WHEN the metadata lists a component result for which the archive holds no data and no files
- THEN the response SHALL list it under `component_results_without_content`

### Requirement: Reading results does not request a study code

Reading results SHALL NOT request a study code unless the caller asks for it. `GET .../studyCodes` creates a
study link on the server when the batch has none, so `list_jatos_results`, `export_jatos_results` and
`export_jatos_result_files` return `run_url: null` with a `run_url_error` naming `get_jatos_study_url`.
`list_jatos_results` and `export_jatos_results` accept `with_run_url=true` (CLI `--with-run-url`), and the
link is then the one of the batch the results were filtered by.

#### Scenario: Reading results leaves no study link behind

- WHEN `list_jatos_results` or `export_jatos_results` is called without `with_run_url`
- THEN no request SHALL be sent to the `studyCodes` endpoint

### Requirement: The command line cannot deploy

The command-line entry SHALL expose packaging, checking, read-only server queries and result retrieval
through the same functions as the MCP tools, and SHALL NOT provide any command that imports, updates or
deletes a study or a component on a JATOS server.

#### Scenario: Import is not a command

- WHEN the command line is invoked with `import`
- THEN it SHALL exit with a usage error and send no request

### Requirement: Batch, batch-session and group-session state is read-only

The toolset SHALL NOT provide any tool that creates, modifies or deletes a batch, a batch session or a group
session. This is a policy, not a consequence of the API: JATOS REST v1.1.0 supports these writes.

A study with `groupStudy: true` SHALL still be packaged, checked, deployed and have its results retrieved like
any other.

#### Scenario: A group study deploys without session tools

- WHEN a source directory with `groupStudy: true` is imported
- THEN the import SHALL succeed under the same gates as any other study
- AND the tool list SHALL contain no tool that writes a batch or session

### Requirement: Identity is compared with the server before an import

`check_jatos_study_identity` SHALL compare a study source's study uuid, component uuids, batch uuids, title
and assets directory name with the studies the token's user can see, using GET requests only and requesting
no study code. It SHALL report one of four combinations (`update`, `update_title_differs`, `new`,
`new_same_title`) and every component or batch uuid that belongs to another study.

#### Scenario: Reading identity leaves nothing behind

- WHEN `check_jatos_study_identity` is called
- THEN only GET requests SHALL be sent and none to the `studyCodes` endpoint

### Requirement: The identity report describes the online study

When the study is online, `check_jatos_study_identity` SHALL also report its locked state, each online
component with its result count, and whether the last deployment appears to have been made by this toolset.

#### Scenario: Online components carry their result counts

- WHEN `check_jatos_study_identity` is called for a study that is on the server
- THEN the response SHALL hold `online_study.locked` and `online_components`, each with a result count

### Requirement: Import refuses a uuid that belongs to another study

`import_jatos_study` SHALL run the same comparison in its pre-flight and SHALL refuse, before any write
request: a component uuid that belongs to another study; and, when the study is not yet on the server, a
batch uuid that belongs to another study.

#### Scenario: A component of another study stops the import before the upload

- WHEN the source's study uuid is not on the server but one of its component uuids belongs to another study
- THEN `import_jatos_study` SHALL refuse without any write request and name that study's id and title

### Requirement: A new identity is made only on request and written to the source

`build_jatos_study` with `new_identity` SHALL replace the study uuid, every component uuid and every batch
uuid in the source's study file, keep the previous file in `<source>.identity-backup/`, return the old and
new values, and then package. It SHALL refuse a source with check errors, SHALL NOT be combined with
`seed_from`, and with `adopt_from` SHALL apply to the first adoption only. Packaging without `new_identity`
SHALL never change a uuid.

#### Scenario: The renewed identity is stable

- WHEN a source was packaged with `new_identity` and is packaged again without it
- THEN both packages SHALL carry the same study uuid and the same sha256

### Requirement: An absolute library path is refused on a server with a path prefix

`import_jatos_study` SHALL refuse before any network request, and name the files, when the target server URL has
a path prefix and an asset loads the JATOS library by `/assets/javascripts/jatos.js`. Without a prefix that path
SHALL NOT be refused.

#### Scenario: Prefix and absolute path

- WHEN the URL is `https://example.org/lab` and `index.html` loads `/assets/javascripts/jatos.js`
- THEN the import SHALL be refused with no request sent

### Requirement: Adoption normalises what JATOS or packaging would reject

Adoption SHALL take archive entry names that start with `/` as relative paths and say so, while still
refusing an entry that would be written outside the archive. It SHALL rewrite a study or component input
stored as a JSON object or array as the equivalent JSON text and report it. The import response SHALL carry
the assets directory name the server actually uses.

#### Scenario: A leading slash

- WHEN an export archive holds `/study.jas` and `/minimal/index.html`
- THEN adoption SHALL succeed and packages built from the source SHALL contain no entry starting with `/`

### Requirement: Only a study or component without results can be deleted

`delete_jatos_study` and `delete_jatos_component` SHALL delete only when the server reports zero results for
the target, read immediately before the DELETE: zero study results in any state and batch for a study, zero
component results for a component. They SHALL refuse when the count cannot be read or understood.

`import_jatos_study` SHALL NOT issue a DELETE.

#### Scenario: One result is enough to refuse

- WHEN a study has one study result in state `PRE`
- THEN `delete_jatos_study` SHALL refuse and send no DELETE

#### Scenario: An unreadable count refuses

- WHEN the result metadata request fails or lacks the result list
- THEN the delete tools SHALL refuse and send no DELETE

### Requirement: Deletion has its own gate, an exact target and an audit trail

The delete tools SHALL refuse when the study is locked, when the human-opened capability gate
`JATOS_ALLOW_DELETE` is closed, and when the given id and uuid do not name the same object on the server. An
active component SHALL additionally need `confirm_active`. Every deletion and refusal SHALL be audited.
`JATOS_ALLOW_DELETE` SHALL be separate from `JATOS_ALLOW_DEPLOY`: neither opens the other, and an agent opens
neither.

#### Scenario: The deployment gate does not open deletion

- WHEN `JATOS_ALLOW_DEPLOY` is `1` and `JATOS_ALLOW_DELETE` is unset
- THEN the delete tools SHALL refuse without any request

### Requirement: The full properties of a study can be read

`get_jatos_study_properties` SHALL return the study's properties, every component's properties and every
batch's properties, read with a single `GET /jatos/api/v1/studies/{id}/properties` carrying
`withComponentProperties=true` and `withBatchProperties=true`, where `{id}` is the study id or uuid as given.
It SHALL NOT request the account-wide study list. It SHALL also return the JATOS fields
`ok`, `study_id`, `study_uuid`, `run_url` and `jatos_gui_url`.

#### Scenario: Batch limits and preserved settings are visible

- WHEN a study has `endRedirectUrl` set and a batch with `maxTotalWorkers` 50
- THEN the response SHALL carry that `endRedirectUrl` and that batch's `maxTotalWorkers`

#### Scenario: Components carry their settings

- WHEN a study has two components
- THEN the response SHALL list both with their `htmlFilePath`, `active`, `reloadable` and component input

#### Scenario: One request for one study

- WHEN the tool is called with a study id or uuid
- THEN exactly one request SHALL be sent, a GET whose path names that study

### Requirement: Reading properties changes nothing on the server

`get_jatos_study_properties` SHALL send only GET requests, SHALL NOT request a study code, and SHALL return
`run_url: null` with a `run_url_error` naming `get_jatos_study_url`. A study reference that is empty or contains
characters other than letters, digits and hyphens SHALL be refused before any request, since it becomes part of
the request path. No tool SHALL send a PATCH to `/studies/{id}/properties` or to `/batches/{id}`.

#### Scenario: No write and no study code

- WHEN `get_jatos_study_properties` is called
- THEN no request other than GET SHALL be sent, and none to the `studyCodes` endpoint

#### Scenario: An unusable study reference is refused before any request

- WHEN the study reference is `..` or `7?x=1`
- THEN the tool SHALL return an error and SHALL send no request

### Requirement: Study members are reported as a count

The properties response SHALL report the number of study members and SHALL NOT include their user names,
which are often e-mail addresses.

#### Scenario: Member names stay out

- WHEN the server returns two members with user names
- THEN the response SHALL carry `member_count` 2 and neither user name

### Requirement: Inputs are returned both parsed and as stored

The study, component and batch inputs SHALL be returned as stored and, when they parse as JSON, also as the
parsed value; a value that does not parse SHALL be reported without failing the call. A server that returns
the study input under `jsonData` SHALL be read the same way.

#### Scenario: A study input in the old alias

- WHEN the server returns `jsonData` `"{\"n\":3}"` and no `studyInput`
- THEN the response's parsed study input SHALL be `{"n":3}`

### Requirement: Batch discovery carries the batch properties

`list_jatos_batches` SHALL additionally report, per batch, its uuid, `maxActiveMembers`, `maxTotalMembers`,
`maxTotalWorkers`, comments and batch input, keeping its existing fields unchanged.

#### Scenario: Existing fields stay

- WHEN `list_jatos_batches` is called
- THEN each batch SHALL still carry `batch_id`, `title`, `active`, `is_default` and `active_worker_types`

### Requirement: The result file index includes results without content

`export_jatos_result_files` SHALL give every component result in scope an index row, with an empty `data_file` and
no files when the archive holds nothing for it, and SHALL name results without any content in
`study_results_without_content`. It SHALL treat unusable metadata as `export_jatos_results` does.

#### Scenario: A component result without content is in the index file

- **WHEN** the metadata lists a component result for which the archive holds nothing
- **THEN** `index.csv` and `index.json` SHALL each have a row for it

### Requirement: Adoption tells when the export carries another study's uuid

`build_jatos_study` SHALL still adopt a native export whose study uuid differs from the one the source
already has, SHALL report both uuids in `adopt.uuid_mismatch`, and SHALL add a note.
The note SHALL say that lab.js and jsPsych Builder write a new uuid on every export while an OSWeb export keeps
its uuid, so a difference there probably means another experiment, and SHALL name the backup of the previous
source when there is one. Otherwise `adopt.uuid_mismatch` SHALL be null. The update target is decided by the
source, so without this a wrong export replaces another study's content under that study's uuid and title.

#### Scenario: Another experiment's export

- WHEN an export with study uuid B is adopted into a source with study uuid A
- THEN the source SHALL keep A, and the response SHALL name both A and B

#### Scenario: The same experiment exported again

- WHEN the export's study uuid equals the source's
- THEN `adopt.uuid_mismatch` SHALL be null

#### Scenario: An export without a study file

- WHEN a folder without a JAS file is adopted into an existing source
- THEN `adopt.uuid_mismatch` SHALL be null

### Requirement: A property the server did not send is distinguishable from an empty one

The properties response SHALL list in `missing_fields` every study, component and batch property the server did
not send. A property sent as null SHALL NOT be listed. A response without a batch list SHALL be reported as an
error and SHALL NOT be presented as a study without batches.

#### Scenario: An absent field is named and a null is not

- WHEN a batch in the response has no `batchInput` key and its `maxTotalWorkers` is null
- THEN `missing_fields` SHALL name that batch's `batchInput` and SHALL NOT name `maxTotalWorkers`

### Requirement: An export never mixes with the result files of an earlier one

`export_jatos_result_files` SHALL refuse an `out_dir` that already holds a result file
(`study_result_<id>/comp-result_<id>/…`) this export would not write, SHALL name such files, and SHALL NOT write,
change or delete anything. Other files in the folder SHALL NOT affect the export.

#### Scenario: A narrower export into the same folder

- **WHEN** a folder holds the export of two results and a new export selects one of them
- **THEN** the tool SHALL return `ok: false` and SHALL leave the folder as it was

#### Scenario: Exporting again to pick up more results

- **WHEN** every result file in the folder is also part of the new export
- **THEN** the export SHALL succeed
