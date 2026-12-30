## ADDED Requirements

### Requirement: An environment token is sent only to the server it belongs to

A token resolved from `JATOS_TOKEN` SHALL be used only when the requested `url` names the same server as
`JATOS_URL`, compared by the same rules as an entry of the credentials file. When `JATOS_URL` is unset or names
another server, the call SHALL be refused before any network request. This SHALL hold whether or not
`JATOS_CREDENTIALS_FILE` is set. The `url` of a call comes from an agent, so it SHALL NOT by itself decide
where a credential goes.

#### Scenario: The environment token reaches its own server

- **WHEN** `token` is omitted, no credentials-file entry matches, and `url` names the same server as `JATOS_URL`
- **THEN** the call SHALL proceed with `JATOS_TOKEN`

#### Scenario: Another server never receives the environment token

- **WHEN** `token` is omitted, no credentials-file entry matches, and `url` names a server other than `JATOS_URL`
- **THEN** the call SHALL be refused and no network request SHALL be made

#### Scenario: An environment token without a server is not used

- **WHEN** `token` is omitted, `JATOS_TOKEN` is set, and `JATOS_URL` is not set
- **THEN** the call SHALL be refused without any network request, and the error SHALL name `JATOS_URL`

## MODIFIED Requirements

### Requirement: Credential failures are distinguishable

Where a call fails for a reason involving credentials, the error SHALL say which it was: no credential source
configured; the source could not be read (named by path, never by content); the source has no entry for this
server; `JATOS_TOKEN` is set but `JATOS_URL` is not; `JATOS_URL` names another server; the server rejected the
credential; the server could not be reached. Whether a credential still works
SHALL be concluded from the server's answer and never from notes in the credential source.

#### Scenario: An unconfigured source differs from an empty lookup

- **WHEN** `token` is omitted and no credential source is configured
- **THEN** the error SHALL say so, and SHALL differ from the error given when a source lacks this server

#### Scenario: A missing JATOS_URL differs from a mismatch

- **WHEN** `JATOS_TOKEN` is set and cannot be used for the requested server
- **THEN** the error SHALL differ between `JATOS_URL` being unset and `JATOS_URL` naming another server
