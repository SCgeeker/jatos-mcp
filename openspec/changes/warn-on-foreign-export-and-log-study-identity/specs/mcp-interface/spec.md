## ADDED Requirements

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
