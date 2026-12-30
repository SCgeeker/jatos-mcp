## ADDED Requirements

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
