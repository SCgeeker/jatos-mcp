## ADDED Requirements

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
