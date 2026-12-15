# jatos-study (delta — add-jatos-properties-read)

## ADDED Requirements

### Requirement: The full properties of a study can be read

`get_jatos_study_properties` SHALL return the study's properties, every component's properties and every
batch's properties, read with a single `GET /jatos/api/v1/studies/{id}/properties` carrying
`withComponentProperties=true` and `withBatchProperties=true`. It SHALL also return the JATOS fields
`ok`, `study_id`, `study_uuid`, `run_url` and `jatos_gui_url`.

#### Scenario: Batch limits and preserved settings are visible

- WHEN a study has `endRedirectUrl` set and a batch with `maxTotalWorkers` 50
- THEN the response SHALL carry that `endRedirectUrl` and that batch's `maxTotalWorkers`

#### Scenario: Components carry their settings

- WHEN a study has two components
- THEN the response SHALL list both with their `htmlFilePath`, `active`, `reloadable` and component input

### Requirement: Reading properties changes nothing on the server

`get_jatos_study_properties` SHALL send only GET requests, SHALL NOT request a study code, and SHALL return
`run_url: null` with a `run_url_error` naming `get_jatos_study_url`. No tool SHALL send a PATCH to
`/studies/{id}/properties` or to `/batches/{id}`.

#### Scenario: No write and no study code

- WHEN `get_jatos_study_properties` is called
- THEN no request other than GET SHALL be sent, and none to the `studyCodes` endpoint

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
