## ADDED Requirements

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
