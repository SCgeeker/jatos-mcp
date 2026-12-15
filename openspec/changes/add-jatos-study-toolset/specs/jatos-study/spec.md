# jatos-study (delta — add-jatos-study-toolset)

## ADDED Requirements

### Requirement: The toolset is script-type agnostic and stops at the deployment layer

The toolset SHALL operate on any JATOS study regardless of how its components were authored, and SHALL
limit itself to four capabilities: packaging a study, checking it statically, deploying it to JATOS, and
retrieving its results.

The toolset SHALL NOT generate study scripts and SHALL NOT execute a study to test its task logic. Script
generation and testing belong to a toolset dedicated to each script type, as `opensesame-osweb-mcp` is for
OpenSesame/OSWeb (owner's ruling, 2026-12-14). JATOS itself requires only that a component is an HTML file
that loads `jatos.js`; a deployment layer that knew more than that about a study would have to be extended
for every new script type.

#### Scenario: No tool depends on an authoring framework

- WHEN the package's declared dependencies are inspected
- THEN they SHALL NOT include `opensesame-core`, `opensesame-extension-osweb`, or any other authoring framework

#### Scenario: No tool runs a study

- WHEN the toolset's tool list is inspected
- THEN no tool SHALL launch a browser or execute a component's script

### Requirement: A study source directory is an unpacked JATOS study archive

A **study source directory** SHALL consist of exactly one JAS file (`*.jas`, JSON, schema `"version": "3"`)
and exactly one study assets directory, normally named after the JAS file's `data.dirName`. This is the layout
a `.jzip` has when unpacked. When the only directory has another name, JATOS renames it to `data.dirName` on
import (`ImportExportService.moveStudyAssetsDir`), so the source is still valid; `check_jatos_study` SHALL warn
and `build_jatos_study` SHALL package the directory under `data.dirName`. jsPsych Builder 4.4.0 exports have
this shape (`dirName` `experiment_0.1.0`, folder `experiment`; local verification, 2026-12-14).

The study source directory is the hand-over interface between a script-type toolset and this toolset. Using
JATOS's own archive layout, rather than a manifest format of our own, means a study exported from the JATOS
GUI and every official example study is already a valid input, and there is no second description of a study
to keep in step with JATOS.

#### Scenario: An official example is a valid source directory

- WHEN an official JATOS example archive is unpacked into an empty directory
- THEN that directory SHALL be accepted as a study source directory without modification

#### Scenario: Two JAS files are rejected

- WHEN a directory contains more than one `*.jas` file
- THEN `check_jatos_study` SHALL report an error naming both files

#### Scenario: A differently named single assets directory is a warning

- WHEN the JAS file's `data.dirName` is `abc` and the only subdirectory is named `xyz`
- THEN `check_jatos_study` SHALL report a warning stating both names, and no error
- AND `build_jatos_study` SHALL write the assets under `abc/` in the archive

### Requirement: Study and component identity is carried by the source, never generated at packaging

The JAS file SHALL carry a `data.uuid` for the study and a `uuid` for every entry of `data.componentList`,
and component uuids SHALL be distinct within a study. `build_jatos_study` and `import_jatos_study` SHALL NOT
generate a missing identity while packaging or deploying. The only exception is adoption (below), which creates
a missing identity once and writes it into the source directory, where it stays.

The study uuid decides which JATOS study a deployment updates; an identity generated at packaging differs on
the next deployment and on another machine, so the overwrite gate could never match. JATOS pairs components
by uuid during an in-place update; a component without a stable uuid is created anew on every import while
the previous one turns inactive, and a participant who started before the update has later data refused.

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
directory, with or without a JAS file). Adoption SHALL merge the export into the study source directory: the
export supplies the assets and, per component, `htmlFilePath`, `title` and the component input; the source
keeps the study `uuid`, `title`, `dirName`, study input, batch list and every other study property, and per
component the `uuid`, `active`, `reloadable` and `comments`. Components SHALL pair by position; when the
counts differ but the export's count equals the number of the source's active components, they SHALL pair with
the active ones in order (a JATOS export keeps the components earlier imports turned inactive, which native
exports do not know); otherwise adoption SHALL be refused unless the caller supplies an explicit mapping. The source
SHALL be changed only if the merged study has no errors.

When the source directory has no JAS file, adoption SHALL create it once, from the export's JAS file with any
missing uuid filled in, or for an export without a JAS file from the components the caller names (or its only
HTML file). Identity created this way is written to the source and SHALL NOT be regenerated later.

Native exporters do not keep identity: lab.js builder and jsPsych Builder write new study and component uuids
on every export, OSWeb writes no component uuid, PsychoPy, SurveyJS and PsyToolkit write no JAS file, and all
of them write a null study input (evaluation of 2026-12-14). Importing such an export directly creates a new
study or a new component on each update and clears the study input; the source directory is therefore the
long-lived copy that owns identity and study input, and a native export is material merged into it.

#### Scenario: A re-export keeps the study's identity

- WHEN the source holds study uuid S and component uuid C, and an export with fresh uuids is adopted
- THEN the source SHALL still hold S and C
- AND its assets and component pages SHALL be those of the export

#### Scenario: Study input survives adoption

- WHEN the source's study input is `{"conditions":["a","b"]}` and the export's is null
- THEN after adoption the source's study input SHALL be `{"conditions":["a","b"]}`

#### Scenario: A changed component count needs a mapping

- WHEN the export has two components and the source has one, and no mapping is given
- THEN adoption SHALL be refused and the source SHALL be unchanged

#### Scenario: An OSWeb export gets a component uuid once

- WHEN an export without a component uuid is adopted into an empty directory and then a later export is adopted
- THEN the first adoption SHALL write a component uuid into the source
- AND the second adoption SHALL keep that uuid while taking the new `htmlFilePath`

When the study is already on a JATOS server, the first adoption SHALL accept `seed_from`: the study's JATOS
export (`export_jatos_study`, a read-only `GET /jatos/api/v1/studies/{id}`). The source SHALL then start as that
export, with the online study uuid, component uuids, study input and batches, and the native export SHALL be
merged into it like any later adoption. Without a seed, the first adoption's response SHALL say that an already
online study needs one. On a local JATOS 3.11.2 (2026-12-14) the unseeded first adoption of an online OSWeb
study minted its own component uuid, and the next import added a component and turned the online one inactive.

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

An overwrite import replaces the online study input wholesale with the JAS value (JATOS
`StudyService.updateStudyCommon`; confirmed on a local JATOS 3.11.2, 2026-12-14). Researchers are encouraged to
change the study input in the JATOS GUI and it is not among the online settings an import keeps, so an online
change would be lost silently. `import_jatos_study` SHALL run this comparison in its pre-flight and refuse a
difference without explicit confirmation (tasks 6.6).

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
tool response SHALL return the same identifier.

After an in-place update, participants who started earlier still run the previous version and write into the
same component, so results can only be told apart by an identifier recorded with the data. This toolset
cannot record it per result for an arbitrary script: recording `jatos_mcp_build_id` in the result data is the
responsibility of the script-type toolset. `check_jatos_study` SHALL warn when no asset refers to the key.

The identifier SHALL be written into the study input under the alias the JAS file already uses
(`studyInput`, or `jsonData` in older exports). When the existing study input is JSON text that is not an
object, `build_jatos_study` SHALL refuse and say so, rather than rewrite the study's input. The identifier
SHALL be computed with any earlier identifier removed, so packaging an unpacked package yields the same
identifier.

#### Scenario: The identifier changes with content

- WHEN one asset file changes by one byte
- THEN the build identifier SHALL change

#### Scenario: A study input that is not an object is refused

- WHEN the JAS file's study input is the JSON text `[1,2,3]`
- THEN `build_jatos_study` SHALL refuse without writing an archive
- AND the refusal SHALL name `jatos_mcp_build_id`

#### Scenario: Repacking a package keeps its identifier

- WHEN an archive built by `build_jatos_study` is unpacked and packaged again
- THEN the build identifier and the archive's SHA-256 SHALL be unchanged

#### Scenario: A study that never reads the identifier draws a warning

- WHEN no file in the assets directory contains `jatos_mcp_build_id`
- THEN `check_jatos_study` SHALL report a warning, not an error

### Requirement: Static checks separate what JATOS rejects from what cannot be seen statically

`check_jatos_study` SHALL return `errors` and `warnings` as separate lists, and SHALL report `ok: true`
exactly when `errors` is empty.

Errors SHALL cover conditions that make the study undeployable or broken on arrival: the JAS file is missing,
duplicated, unparseable, or fails a rule the JATOS importer itself applies (supported `version`; titles present,
at most 255 characters and free of HTML; a valid `dirName`; `htmlFilePath` matching JATOS's path pattern;
study, component and batch input that is JSON text; known worker types); identity is missing or duplicated;
a component's `htmlFilePath` does not exist inside the assets directory or resolves outside it; no directory
named `data.dirName` exists and the top level does not hold exactly one directory; there is more than one
top-level directory; the assets contain a symbolic link.

The importer rules are taken from the JATOS source of the version this toolset targets
(`ImportExportService`, `StudyDeserializer`, `StudyProperties`, `ComponentProperties`, `BatchProperties`),
not from a separately published schema: an error reported here is then an error JATOS would raise, and the
rules move with the pinned JATOS version.

Warnings SHALL cover `jatos.js` wiring that a static scan cannot settle: a component's HTML does not load
`jatos.js` by a script element and no asset loads it at run time; no asset calls a function that submits result
data or uploads a result file; no asset calls a function that ends the study or starts another component; an
asset is loaded by absolute path or plain `http://`.

The scan SHALL NOT warn about wiring that official JATOS examples use and that works: `jatos.js` loaded at run
time (a string literal naming it, such as `jQuery.getScript("jatos.js")`); calls through a variable assigned
from `jatos` or `window.jatos`; and JATOS's own absolute path `/assets/javascripts/jatos.js`. JATOS's
documentation recommends a wiring but sets no hard rule, so a warning that fires on a working official example
teaches users to ignore warnings.

Wiring findings are warnings because authoring frameworks wrap the `jatos.*` calls inside their own
libraries, where a textual scan does not find them. A warning is not a runtime verdict: whether a study
actually delivers data is established by running it, which is outside this toolset.

#### Scenario: Official examples pass without errors

- WHEN `check_jatos_study` runs on an unpacked official example study
- THEN `errors` SHALL be empty

#### Scenario: A missing component file is an error

- WHEN a component's `htmlFilePath` names a file absent from the assets directory
- THEN `errors` SHALL name the component and the missing path

#### Scenario: A path escaping the assets directory is an error

- WHEN a component's `htmlFilePath` is `../other/index.html`
- THEN `errors` SHALL report it and `ok` SHALL be `false`

#### Scenario: Runtime-loaded jatos.js is not warned about

- WHEN a component's HTML has no script element for `jatos.js` and an asset calls `jQuery.getScript("jatos.js")`
- THEN `warnings` SHALL NOT contain a missing-`jatos.js` warning for that component

#### Scenario: Calls through an alias count

- WHEN an asset assigns `api = window.jatos` and calls `api.submitResultData(...)` and `api.endStudy()`
- THEN `warnings` SHALL NOT report missing submit or end calls

#### Scenario: Missing wiring is a warning

- WHEN a component's HTML contains no reference to `jatos.js`
- THEN `warnings` SHALL name that component and `ok` SHALL remain `true`

### Requirement: Deployment keeps every gate of the OpenSesame client

`import_jatos_study` SHALL enforce, with the same order and fail-closed behaviour as
`opensesame-osweb-mcp`'s `jatos_import_study`: the human-opened deployment capability gate; the identity
gate; the overwrite gate requiring an explicit `overwrite_study_id` that matches the server's study of the
same uuid; refusal of a locked study before import; a second explicit confirmation for a large content
change. Overwriting an existing study SHALL be an in-place update and SHALL NOT issue a DELETE.

These behaviours were established against real servers and real studies. Generalising the input from one
script type to any study is no reason to re-decide them.

#### Scenario: A closed deployment gate refuses before packaging

- WHEN `JATOS_ALLOW_DEPLOY` is not `1` or `true` in the server's start-up environment
- THEN `import_jatos_study` SHALL refuse without creating a `.jzip` and without any network request

#### Scenario: An existing study is not overwritten without an explicit target

- WHEN the server already holds a study with the source's uuid and `overwrite_study_id` is not given
- THEN `import_jatos_study` SHALL refuse and SHALL state the existing study's id

`import_jatos_study` MAY resolve an omitted token from `JATOS_CREDENTIALS_FILE` / `JATOS_TOKEN`, as the
read-only tools do, so that a token need not enter the conversation (ruled by csc, 2026-12-15; the OpenSesame
client does not). Resolution SHALL come after the capability gate and the converted-source gate, SHALL never
stand in for `JATOS_ALLOW_DEPLOY`, and an unresolvable token SHALL be refused before any network request.

#### Scenario: A resolved token does not open the gate

- WHEN `JATOS_ALLOW_DEPLOY` is unset and a token is available in the environment
- THEN `import_jatos_study` SHALL refuse without any network request

### Requirement: Deployment accepts only a converted study source

`import_jatos_study` SHALL take a study source directory and SHALL refuse, before any network request,
an input that is a file (a `.jzip` or other archive) or a directory for which `check_jatos_study` reports
an error. The refusal SHALL say how to convert the export: adopt it into a long-lived source with
`build_jatos_study(adopt_from=...)`, seeded from the study's JATOS export when the study is already online.

Native exporters do not keep identity: lab.js and jsPsych Builder mint new study and component uuids on
every export, and OSWeb writes no component uuid (verified on JATOS 3.11.2, 2026-12-14). Importing such an
export directly creates a second study or adds components and turns the running ones inactive. The owner
ruled (2026-12-14) that deployment must confirm the study has been converted first.

When the source's uuid is not on the server but a study with the same title is, `import_jatos_study`
SHALL refuse unless `confirm_new_study` is true. A new uuid under a title already in use is what an
unconverted re-export looks like once unpacked, and letting it through splits one study's data in two.

#### Scenario: An archive is refused with conversion help

- WHEN `import_jatos_study` is given the path of a `.jzip`
- THEN it SHALL refuse without any network request
- AND the refusal SHALL name `build_jatos_study` and `adopt_from`

#### Scenario: A source with check errors is refused

- WHEN the source's `.jas` lacks a component uuid
- THEN `import_jatos_study` SHALL refuse without any network request and list the errors

#### Scenario: A new uuid under an existing title is refused

- WHEN no study on the server has the source's uuid and one has the same title
- THEN `import_jatos_study` SHALL refuse without any write request and name that study
- AND with `confirm_new_study` true it SHALL create a new study

### Requirement: An in-place update pairs components by uuid and protects running components

When the study exists, `import_jatos_study` SHALL pair source and online components by uuid and SHALL
report which are matched, added, and deactivated. Settings maintained on the server SHALL be preserved for
the study and for **every** matched component. An update that would deactivate a component that is active
online SHALL be refused unless `confirm_content_change` is true; the refusal SHALL name the component.

JATOS turns an online component absent from the import inactive and keeps its results (verified on JATOS
3.11.2 with real data, 2026-12-14). A participant who is in that component when it turns inactive has later
data refused, which is the one way an update harms a running study. Adding a component harms nobody and
needs no extra confirmation. The content-magnitude confirmation SHALL use measures that exist for any
script type: the title, the number of active components, and the total size of the assets; it SHALL be
skipped when the online build identifier equals the local one.

#### Scenario: A multi-component study updates in place

- WHEN a two-component source is imported over the same two components
- THEN both component ids SHALL be unchanged and both SHALL stay active

#### Scenario: Deactivating an active component needs confirmation

- WHEN the server has an active component whose uuid is not in the source
- THEN the update SHALL be refused without any write request and SHALL name that component
- AND with `confirm_content_change` true the component SHALL become inactive, not deleted

#### Scenario: Identical content needs no confirmation

- WHEN the online study input carries the local build identifier
- THEN `content_check` SHALL be `identical` and no content confirmation SHALL be required

### Requirement: An update never replaces a differing study input silently

Before writing, `import_jatos_study` SHALL compare the server's study input with the source's (ignoring the
reserved build identifier). When they differ it SHALL refuse unless `confirm_study_input_change` is true,
and the refusal SHALL list the differing keys and name `check_jatos_study_input(write_back=True)` as the way
to keep the server's value. The study input SHALL NOT be among the settings carried over from the server.

An overwrite replaces the online study input wholesale with the `.jas` value, and `keepProperties=true`
would keep it only by dropping the new build identifier (both verified on JATOS 3.11.2). Since the source
owns the study input, the choice between the two values is the researcher's and has to be made knowingly.

#### Scenario: An online edit blocks the update

- WHEN the server's study input has a key the source lacks
- THEN the update SHALL be refused without any write request and the server's value SHALL be unchanged

#### Scenario: The source wins when confirmed

- WHEN the same update is repeated with `confirm_study_input_change` true
- THEN the online study input SHALL equal the source's plus the build identifier

### Requirement: Results can be retrieved without assuming their format

`export_jatos_result_files` SHALL write every component result's data and every uploaded result file
unchanged, in the layout of the JATOS results archive, and SHALL write an index with one row per component
result naming the study result, worker, state, batch and the **component** (id, uuid, title). It SHALL
verify batch ownership as `export_jatos_results` does, SHALL refuse an archive with an entry that would be
written outside the output directory, and SHALL report component results listed in the metadata for which
the archive holds no content.

`export_jatos_results` flattens rows that are JSON objects into one CSV, which fits OSWeb. Other libraries
submit CSV, a single JSON document or plain text, or upload audio, video and images; none of that can be
flattened, and in a multi-component study a result means nothing without knowing which component produced it.

Reading results SHALL NOT request a study code unless the caller asks for it. `GET .../studyCodes` creates a
study link on the server when the batch has none, so `list_jatos_results`, `export_jatos_results` and
`export_jatos_result_files` return `run_url: null` with a `run_url_error` naming `get_jatos_study_url`.
`list_jatos_results` and `export_jatos_results` accept `with_run_url=true` (CLI `--with-run-url`), and the
link is then the one of the batch the results were filtered by.

#### Scenario: Reading results leaves no study link behind

- WHEN `list_jatos_results` or `export_jatos_results` is called without `with_run_url`
- THEN no request SHALL be sent to the `studyCodes` endpoint

#### Scenario: Data that is not JSON is preserved

- WHEN a component result's data is CSV text
- THEN the written `data.txt` SHALL be byte-identical to it

#### Scenario: Uploaded files are retrieved

- WHEN a component result has an uploaded file
- THEN that file SHALL be written under the result's `files/` directory and listed in the index

#### Scenario: Every result names its component

- WHEN the archive holds results of two components
- THEN each index row SHALL carry the component id and uuid of its result

### Requirement: The command line cannot deploy

The command-line entry SHALL expose packaging, checking, read-only server queries and result retrieval
through the same functions as the MCP tools, and SHALL NOT provide any command that imports, updates or
deletes a study or a component on a JATOS server.

The deployment gate is hard on the MCP server because `JATOS_ALLOW_DEPLOY` comes from the environment the
host started the server with. On a command line, whoever has a shell sets the variable on the same line,
so the same gate would look identical and stop nothing (owner's ruling, 2026-12-14).

#### Scenario: Import is not a command

- WHEN the command line is invoked with `import`
- THEN it SHALL exit with a usage error and send no request

### Requirement: Batch, batch-session and group-session state is read-only

The toolset SHALL NOT provide any tool that creates, modifies or deletes a batch, a batch session or a group
session. This is a policy, not a consequence of the API: JATOS REST v1.1.0 supports these writes.

Condition assignment and multi-participant studies keep their live state in the batch and group sessions;
changing that state from outside changes an experiment while participants are in it. A study with
`groupStudy: true` SHALL still be packaged, checked, deployed and have its results retrieved like any other.

#### Scenario: A group study deploys without session tools

- WHEN a source directory with `groupStudy: true` is imported
- THEN the import SHALL succeed under the same gates as any other study
- AND the tool list SHALL contain no tool that writes a batch or session

### Requirement: Identity is compared with the server before an import

`check_jatos_study_identity` SHALL compare a study source's study uuid, component uuids, batch uuids, title
and assets directory name with the studies the token's user can see, using GET requests only and requesting
no study code. It SHALL report one of four combinations (`update`, `update_title_differs`, `new`,
`new_same_title`), every component or batch uuid that belongs to another study, and, when the study is
online, its locked state, each online component with its result count, and whether the last deployment
appears to have been made by this toolset.

`import_jatos_study` SHALL run the same comparison in its pre-flight and SHALL refuse, before any write
request: a component uuid that belongs to another study; and, when the study is not yet on the server, a
batch uuid that belongs to another study.

JATOS treats the three uuids differently: a known study uuid means overwrite, a component uuid of another
study is refused with 403 after the upload, and a batch uuid that another study uses makes a first import
fail with 500 on a database unique index while leaving an orphan assets directory on the server's disk
(JATOS 3.11.2). Refusing before the upload is therefore required, not a convenience. Native exporters do the
opposite and change uuids on every export. One report covers both directions.

#### Scenario: A component of another study stops the import before the upload

- WHEN the source's study uuid is not on the server but one of its component uuids belongs to another study
- THEN `import_jatos_study` SHALL refuse without any write request and name that study's id and title

#### Scenario: Reading identity leaves nothing behind

- WHEN `check_jatos_study_identity` is called
- THEN only GET requests SHALL be sent and none to the `studyCodes` endpoint

### Requirement: A new identity is made only on request and written to the source

`build_jatos_study` with `new_identity` SHALL replace the study uuid, every component uuid and every batch
uuid in the source's study file, keep the previous file in `<source>.identity-backup/`, return the old and
new values, and then package. It SHALL refuse a source with check errors, SHALL NOT be combined with
`seed_from`, and with `adopt_from` SHALL apply to the first adoption only. Packaging without `new_identity`
SHALL never change a uuid.

This is the rule adoption already follows for a missing uuid: identity is created once and fixed in the
source. The result is a new study with no connection to the results, links or batches of the old one.

#### Scenario: The renewed identity is stable

- WHEN a source was packaged with `new_identity` and is packaged again without it
- THEN both packages SHALL carry the same study uuid and the same sha256

### Requirement: An absolute library path is refused on a server with a path prefix

When the target server URL has a path prefix and an asset loads the JATOS library by
`/assets/javascripts/jatos.js`, `import_jatos_study` SHALL refuse before any network request and name the
files. Without a prefix that path SHALL NOT be refused.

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
component results for a component. They SHALL refuse when the count cannot be read or understood, when the
study is locked, when the human-opened capability gate `JATOS_ALLOW_DELETE` is closed, and when the given id
and uuid do not name the same object on the server. An active component SHALL additionally need
`confirm_active`. Every deletion and refusal SHALL be audited. `import_jatos_study` SHALL NOT issue a DELETE.

Owner's ruling, 2026-12-15: the principle is no longer "never delete" but "delete only what has no results".
`JATOS_ALLOW_DELETE` is separate from `JATOS_ALLOW_DEPLOY`; neither opens the other, and an agent opens
neither.

#### Scenario: One result is enough to refuse

- WHEN a study has one study result in state `PRE`
- THEN `delete_jatos_study` SHALL refuse and send no DELETE

#### Scenario: An unreadable count refuses

- WHEN the result metadata request fails or lacks the result list
- THEN the delete tools SHALL refuse and send no DELETE

#### Scenario: The deployment gate does not open deletion

- WHEN `JATOS_ALLOW_DEPLOY` is `1` and `JATOS_ALLOW_DELETE` is unset
- THEN the delete tools SHALL refuse without any request
