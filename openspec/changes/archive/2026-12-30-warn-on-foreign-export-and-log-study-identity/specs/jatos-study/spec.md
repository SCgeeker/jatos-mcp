## ADDED Requirements

### Requirement: Adoption tells when the export carries another study's uuid

`build_jatos_study` SHALL still adopt a native export whose study uuid differs from the one the source
already has, SHALL report both uuids in `adopt.uuid_mismatch`, and SHALL add a note.
The note SHALL say that lab.js and jsPsych Builder write a new uuid on every export while an OSWeb export keeps
its uuid, so a difference there probably means another experiment, and SHALL name the backup of the previous
source when there is one. Otherwise `adopt.uuid_mismatch` SHALL be null. The update target is decided by the
source, so without this a wrong export replaces another study's content under that study's uuid and title.

#### Scenario: Another experiment's export

- WHEN an export with study uuid B is adopted into a source with study uuid A
- THEN the source SHALL keep A, and the response SHALL name both A and B

#### Scenario: The same experiment exported again

- WHEN the export's study uuid equals the source's
- THEN `adopt.uuid_mismatch` SHALL be null

#### Scenario: An export without a study file

- WHEN a folder without a JAS file is adopted into an existing source
- THEN `adopt.uuid_mismatch` SHALL be null
