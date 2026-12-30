## ADDED Requirements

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
