## ADDED Requirements

### Requirement: A property the server did not send is distinguishable from an empty one

The properties response SHALL list in `missing_fields` every study, component and batch property the server did
not send. A property sent as null SHALL NOT be listed. A response without a batch list SHALL be reported as an
error and SHALL NOT be presented as a study without batches.

#### Scenario: An absent field is named and a null is not

- WHEN a batch in the response has no `batchInput` key and its `maxTotalWorkers` is null
- THEN `missing_fields` SHALL name that batch's `batchInput` and SHALL NOT name `maxTotalWorkers`

## MODIFIED Requirements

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
