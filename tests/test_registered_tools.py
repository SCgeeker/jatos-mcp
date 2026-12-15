"""The registered tool list is part of the interface: a tool the README and the prompts name must be
callable. `get_jatos_status` lost its decorator when the client was ported and nothing noticed, because
every test called the function directly (found 2026-12-15).

openspec: mcp-interface "Tool names are verb_noun from an allowed verb set".
"""
import re
from pathlib import Path

from jatos_mcp import server as srv

EXPECTED = {
    "get_jatos_status", "list_jatos_studies", "get_jatos_study_url", "list_jatos_batches",
    "list_jatos_results", "export_jatos_results", "export_jatos_result_files", "export_jatos_study",
    "check_jatos_study", "check_jatos_study_input", "check_jatos_study_identity", "build_jatos_study",
    "import_jatos_study", "delete_jatos_study", "delete_jatos_component",
    "get_jatos_study_properties",
}
VERBS = {"open", "list", "get", "set", "save", "build", "run", "check", "import", "export", "delete"}


def _registered():
    return {t.name for t in srv.mcp._tool_manager.list_tools()}


def test_the_registered_tools_are_exactly_the_documented_ones():
    assert _registered() == EXPECTED


def test_every_tool_name_starts_with_an_allowed_verb():
    assert all(name.split("_", 1)[0] in VERBS for name in _registered())


def test_every_tool_the_readme_names_is_registered():
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text("utf-8")
    named = set(re.findall(r"`((?:%s)_jatos_[a-z_]+)`" % "|".join(sorted(VERBS)), readme))
    assert named and named <= _registered(), named - _registered()
