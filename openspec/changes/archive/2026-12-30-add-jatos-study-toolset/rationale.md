# Rationale for the `jatos-study` requirements

Why each requirement in `specs/jatos-study/spec.md` reads as it does. The requirement text itself is kept
to the rule; the reasons and the evidence behind it are here, under the requirement's name.

## The toolset is script-type agnostic and stops at the deployment layer

The toolset SHALL NOT generate study scripts and SHALL NOT execute a study to test its task logic. Script
generation and testing belong to a toolset dedicated to each script type, as `opensesame-osweb-mcp` is for
OpenSesame/OSWeb (owner's ruling, 2026-12-14). JATOS itself requires only that a component is an HTML file
that loads `jatos.js`; a deployment layer that knew more than that about a study would have to be extended
for every new script type.

## A study source directory is an unpacked JATOS study archive

The study source directory is the hand-over interface between a script-type toolset and this toolset. Using
JATOS's own archive layout, rather than a manifest format of our own, means a study exported from the JATOS
GUI and every official example study is already a valid input, and there is no second description of a study
to keep in step with JATOS.

## A single assets directory with another name is packaged under dirName

JATOS renames the only directory to `data.dirName` on import (`ImportExportService.moveStudyAssetsDir`). jsPsych Builder 4.4.0 exports have this shape (`dirName` `experiment_0.1.0`, folder `experiment`; local verification, 2026-12-14).

## Study and component identity is carried by the source, never generated at packaging

The study uuid decides which JATOS study a deployment updates; an identity generated at packaging differs on
the next deployment and on another machine, so the overwrite gate could never match. JATOS pairs components
by uuid during an in-place update; a component without a stable uuid is created anew on every import while
the previous one turns inactive, and a participant who started before the update has later data refused.

## A native export is adopted into the source, which keeps identity and study input

The study properties the source keeps include `uuid`, `title`, `dirName`, the study input and the batch list.

Native exporters do not keep identity: lab.js builder and jsPsych Builder write new study and component uuids
on every export, OSWeb writes no component uuid, PsychoPy, SurveyJS and PsyToolkit write no JAS file, and all
of them write a null study input (evaluation of 2026-12-14). Importing such an export directly creates a new
study or a new component on each update and clears the study input; the source directory is therefore the
long-lived copy that owns identity and study input, and a native export is material merged into it.

## Adoption pairs components by position or by an explicit mapping

A JATOS export keeps the components that earlier imports turned inactive, which native exports do not know; pairing with the active ones covers that case.

## The first adoption of an online study is seeded from its JATOS export

On a local JATOS 3.11.2 (2026-12-14) the unseeded first adoption of an online OSWeb study minted its own component uuid, and the next import added a component and turned the online one inactive.

## The source owns the study input, and a difference with the server is shown before import

An overwrite import replaces the online study input wholesale with the JAS value (JATOS
`StudyService.updateStudyCommon`; confirmed on a local JATOS 3.11.2, 2026-12-14). Researchers are encouraged to
change the study input in the JATOS GUI and it is not among the online settings an import keeps, so an online
change would be lost silently. `import_jatos_study` SHALL run this comparison in its pre-flight and refuse a
difference without explicit confirmation (tasks 6.6).

## Every package carries a build identifier the study can read

After an in-place update, participants who started earlier still run the previous version and write into the same component, so results can only be told apart by an identifier recorded with the data. This toolset cannot record it per result for an arbitrary script: recording `jatos_mcp_build_id` in the result data is the responsibility of the script-type toolset.

## Errors cover what the JATOS importer rejects

The importer rules are taken from the JATOS source of the version this toolset targets
(`ImportExportService`, `StudyDeserializer`, `StudyProperties`, `ComponentProperties`, `BatchProperties`),
not from a separately published schema: an error reported here is then an error JATOS would raise, and the
rules move with the pinned JATOS version.

## Wiring that a static scan cannot settle is a warning

JATOS serves every component at `/publix/<study result>/<component uuid>/start`, whatever folder its file is
in, so `../jatos.js` from a page in a subfolder answers 404 (seen on JATOS 3.11.3, 2026-12-15, task 8b.11).

Wiring findings are warnings because authoring frameworks wrap the `jatos.*` calls inside their own
libraries, where a textual scan does not find them. A warning is not a runtime verdict: whether a study
actually delivers data is established by running it, which is outside this toolset.

## Working wiring of official examples is not warned about

JATOS's documentation recommends a wiring but sets no hard rule, so a warning that fires on a working official example teaches users to ignore warnings.

## Deployment keeps every gate of the OpenSesame client

These behaviours were established against real servers and real studies. Generalising the input from one
script type to any study is no reason to re-decide them.

## Deployment accepts only a converted study source

Native exporters do not keep identity: lab.js and jsPsych Builder mint new study and component uuids on
every export, and OSWeb writes no component uuid (verified on JATOS 3.11.2, 2026-12-14). Importing such an
export directly creates a second study or adds components and turns the running ones inactive. The owner
ruled (2026-12-14) that deployment must confirm the study has been converted first.

## A new uuid under a title already in use needs confirmation

A new uuid under a title already in use is what an unconverted re-export looks like once unpacked, and letting it through splits one study's data in two.

## An in-place update pairs components by uuid and protects running components

JATOS turns an online component absent from the import inactive and keeps its results (verified on JATOS 3.11.2 with real data, 2026-12-14). A participant who is in that component when it turns inactive has later data refused, which is the one way an update harms a running study. Adding a component harms nobody.

## An update never replaces a differing study input silently

An overwrite replaces the online study input wholesale with the `.jas` value, and `keepProperties=true`
would keep it only by dropping the new build identifier (both verified on JATOS 3.11.2). Since the source
owns the study input, the choice between the two values is the researcher's and has to be made knowingly.

## Results can be retrieved without assuming their format

`export_jatos_results` flattens rows that are JSON objects into one CSV, which fits OSWeb. Other libraries
submit CSV, a single JSON document or plain text, or upload audio, video and images; none of that can be
flattened, and in a multi-component study a result means nothing without knowing which component produced it.

## The command line cannot deploy

The deployment gate is hard on the MCP server because `JATOS_ALLOW_DEPLOY` comes from the environment the
host started the server with. On a command line, whoever has a shell sets the variable on the same line,
so the same gate would look identical and stop nothing (owner's ruling, 2026-12-14).

## Batch, batch-session and group-session state is read-only

Condition assignment and multi-participant studies keep their live state in the batch and group sessions; changing that state from outside changes an experiment while participants are in it.

## Identity is compared with the server before an import

JATOS treats the three uuids differently: a known study uuid means overwrite, a component uuid of another
study is refused with 403 after the upload, and a batch uuid that another study uses makes a first import
fail with 500 on a database unique index while leaving an orphan assets directory on the server's disk
(JATOS 3.11.2). Refusing before the upload is therefore required, not a convenience. Native exporters do the
opposite and change uuids on every export. One report covers both directions.

## A new identity is made only on request and written to the source

This is the rule adoption already follows for a missing uuid: identity is created once and fixed in the
source. The result is a new study with no connection to the results, links or batches of the old one.

## Only a study or component without results can be deleted

Owner's ruling, 2026-12-15: the principle is no longer "never delete" but "delete only what has no results".
