# Test porting record

Source: `opensesame-osweb-mcp` commit `85948cf`, `opensesame-mcp/tests/`.

Tests that call `jatos_import_study` or need an `.osexp` are **deferred** to the step that
generalises deployment (tasks section 6); they are listed here so none is lost silently.

| File | Ported | Deferred |
|---|---|---|
| `test_credential_resolution.py` | 12 | 1 |
| `test_jatos_batch_awareness.py` | 15 | 0 |
| `test_jatos_client_hardening.py` | 7 | 4 |
| `test_jatos_results_export.py` | 14 | 0 |
| `test_jatos_run_url.py` | 5 | 6 |
| `test_results_parse_no_silent_loss.py` | 12 | 0 |
| `test_script_launch.py` | 4 | 1 |
| `test_server_build_resource.py` | 9 | 0 |
| `test_session_resources.py` | 1 | 4 |
| `test_agent_boundaries.py` | 1 | 9 |
| `test_batch_id_narrows.py` | 7 | 0 |
| `test_null_run_url_explained.py` | 4 | 0 |

The last two files, three tests of `test_jatos_run_url.py` and `test_tools_request_the_normalized_path` were
ported on 2026-12-30 from source commit `56cdefd`, before the source project removes its JATOS tools
(change `specify-result-csv-and-rest-facts`).

## Adapted

- `test_null_run_url_explained.py`: `list_jatos_results` is called with `with_run_url=True`, because here it does
  not request a study code by default.
- `test_server_build_resource.py`: removed `test_resource_does_not_mutate_state` (it asserts on the
  OpenSesame experiment handle store, which does not exist here) and the `_varscan.py` assertion.
- `test_jatos_results_export.py`: four tests read `jatos_results_drm.zip` in the source project, a
  results archive captured from a real JATOS server. That capture stays in the private source
  repository. Here `_fixture_bytes()` builds a synthetic archive of the same structure with invented
  values (owner's approval, 2026-12-14), so the four tests run. Real data is checked locally only.
  Expected counts, result ids, workers and states are derived from the archive itself, so the same
  tests run on real archives: set `JATOS_MCP_RESULTS_ZIP` to one or more results zips (separated by
  `os.pathsep`, `;` on Windows) kept outside the repository. Never commit real participant data:
  this repository may be made public.

## Deferred tests: how they were covered

The import tool was generalised rather than ported, so the deferred tests were rewritten against a
study source directory in `tests/test_import_jatos_study.py` instead of copied. Behaviour covered
there: capability gate, overwrite gate (missing and mismatched id), fail-closed pre-flight, in-place
update without DELETE, study-code link and null link, URL normalisation, JATOS error body, missing
id resolved by uuid, `ok` never true without a study id, audit and token redaction.
One behaviour was reversed on purpose: `test_import_study_does_not_resolve_credentials` has no
counterpart, because import now resolves an omitted token (owner's ruling, 2026-12-15); the tests
`test_omitted_token_is_resolved_from_the_environment` and
`test_resolving_a_token_does_not_open_the_deploy_gate` hold the new rule. Not carried over because they are OSWeb- or OpenSesame-specific:
`test_varscan_path_works_in_script_mode` and the four `osexp://` resource tests.

The original names, for reference:

### `test_credential_resolution.py`
- `test_import_study_does_not_resolve_credentials`

### `test_jatos_client_hardening.py`
- `test_trailing_slash_url_builds_single_slash_path`
- `test_import_error_carries_jatos_body`
- `test_import_resolves_missing_id_by_uuid`
- `test_ok_true_never_ships_empty_study_id`

### `test_jatos_run_url.py`
- `test_import_run_url_is_study_code_link`
- `test_study_code_requested_as_general_multiple`
- `test_study_code_response_shapes_tolerated`
- `test_missing_code_yields_null_link_not_broken_one`
- `test_empty_code_list_yields_null_link`
- `test_overwrite_posts_singular_and_never_deletes`

### `test_script_launch.py`
- `test_varscan_path_works_in_script_mode`

### `test_session_resources.py`
- `test_osexp_metadata_resource`
- `test_osexp_items_resource`
- `test_osexp_item_resource`
- `test_osexp_inline_resource_returns_text`

### `test_agent_boundaries.py`
- `test_deploy_refused_without_capability_flag`
- `test_deploy_refusal_names_flag`
- `test_deploy_allowed_with_flag_fresh_import`
- `test_overwrite_refused_without_explicit_id`
- `test_overwrite_refused_on_mismatched_id`
- `test_overwrite_with_exact_id_updates_in_place`
- `test_existence_check_failure_fails_closed`
- `test_audit_jsonl_written_and_token_redacted`
- `test_audit_failure_does_not_break_tool`
