## ADDED Requirements

### Requirement: The result file index includes results without content

`export_jatos_result_files` SHALL give every component result in scope an index row, with an empty `data_file` and
no files when the archive holds nothing for it, and SHALL name results without any content in
`study_results_without_content`. It SHALL treat unusable metadata as `export_jatos_results` does.

#### Scenario: A component result without content is in the index file

- **WHEN** the metadata lists a component result for which the archive holds nothing
- **THEN** `index.csv` and `index.json` SHALL each have a row for it
