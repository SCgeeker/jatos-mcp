# jatos-mcp -- script-type agnostic MCP/CLI toolset for JATOS.
# Copyright 2026 Sau-Chin Chen
# Licensed under the Apache License, Version 2.0; see the LICENSE file in this directory.
"""Command-line entry to the same functions the MCP tools call (tasks section 8).

    uv run python src/jatos_mcp/cli.py check  <source_dir>
    uv run python src/jatos_mcp/cli.py build  <source_dir> [--out x.jzip] [--adopt-from export.jzip]
    uv run python src/jatos_mcp/cli.py status --url https://jatos.example.org

**There is no deploy command, by design** (design D6, owner's ruling 2026-12-14).  The MCP
server's deployment gate is hard because ``JATOS_ALLOW_DEPLOY`` is read from the environment
the host started the server with, which an agent cannot change.  A command line has no such
property: whoever has a shell can set the variable on the same line.  Deployment therefore
goes through the MCP tool ``import_jatos_study`` only.  For the same reason there is no delete
command: ``delete_jatos_study`` / ``delete_jatos_component`` are MCP tools behind
``JATOS_ALLOW_DELETE``.  ``check-input --write-back``, ``build --adopt-from`` and
``build --new-identity`` write local files; nothing here changes a JATOS server.

Every command prints one JSON document on stdout.  Exit status: 0 when the result is ok,
1 when it reports an error, 2 on a usage error.  Credentials are resolved as in the MCP tools
(``--token``, else ``JATOS_CREDENTIALS_FILE``, else ``JATOS_TOKEN`` when ``--url`` is the server
named by ``JATOS_URL``); a token is never printed.
"""

from __future__ import annotations

import argparse
import json
import sys

try:
    from . import server as _srv
except ImportError:  # started as a script: no parent package (BUG-019)
    import server as _srv  # type: ignore[no-redef]

#: Commands that would change a JATOS server.  None exist; the test suite pins this.
DEPLOY_COMMANDS: tuple[str, ...] = ()


def _add_server(p: argparse.ArgumentParser) -> None:
    p.add_argument("--url", required=True, help="JATOS server root, e.g. https://jatos.example.org")
    p.add_argument("--token", default="", help="API token; omit to use the credentials file, or JATOS_TOKEN for JATOS_URL")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="jatos-cli",
        description="Package, check and inspect JATOS studies and retrieve results. "
                    "Deployment is not available here; use the MCP tool import_jatos_study.")
    sub = ap.add_subparsers(dest="command", required=True, metavar="command")

    p = sub.add_parser("check", help="static check of a study source directory")
    p.add_argument("source_dir")

    p = sub.add_parser("build", help="package a study source directory into a .jzip")
    p.add_argument("source_dir")
    p.add_argument("--out", default="", help="output .jzip (default: <source_dir>.jzip)")
    p.add_argument("--adopt-from", default="", help="native export (.jzip or folder) to merge into the source first")
    p.add_argument("--seed-from", default="", help="the study's JATOS export, for the first adoption of an online study")
    p.add_argument("--study-title", default="", help="title when the source is created from a folder without .jas")
    p.add_argument("--component-map", default="", help="JSON list: per export component, source index or null")
    p.add_argument("--new-identity", action="store_true",
                   help="write NEW study, component and batch uuids into the source first "
                        "(only for a source that is really a different study)")

    p = sub.add_parser("check-identity",
                       help="compare a source's uuids, title and directory name with the server (read-only)")
    _add_server(p)
    p.add_argument("source_dir")

    p = sub.add_parser("status", help="connection and token check")
    _add_server(p)

    p = sub.add_parser("studies", help="list studies")
    _add_server(p)

    p = sub.add_parser("url", help="participant link (study code) of a study")
    _add_server(p)
    p.add_argument("study_uuid")
    p.add_argument("--batch-id", default="")
    p.add_argument("--worker-type", default="GeneralMultiple")

    p = sub.add_parser("batches", help="batches of a study and their active worker types (read-only)")
    _add_server(p)
    p.add_argument("study")

    p = sub.add_parser("properties",
                       help="full properties of a study, its components and batches (read-only)")
    _add_server(p)
    p.add_argument("study")

    p = sub.add_parser("results", help="what results a study has (counts by state)")
    _add_server(p)
    p.add_argument("study")
    p.add_argument("--batch-id", default="")
    p.add_argument("--with-run-url", action="store_true",
                   help="also return the participant link (asks JATOS for a study code, "
                        "which creates a study link if the batch has none)")

    p = sub.add_parser("export-results", help="results flattened to one CSV (rows must be JSON objects)")
    _add_server(p)
    p.add_argument("study")
    p.add_argument("out_csv")
    p.add_argument("--state", default="")
    p.add_argument("--batch-id", default="")
    p.add_argument("--with-run-url", action="store_true",
                   help="also return the participant link (asks JATOS for a study code, "
                        "which creates a study link if the batch has none)")

    p = sub.add_parser("export-files", help="result data and uploaded files, unchanged, with an index")
    _add_server(p)
    p.add_argument("study")
    p.add_argument("out_dir")
    p.add_argument("--state", default="")
    p.add_argument("--batch-id", default="")

    p = sub.add_parser("export-study", help="download a study's JATOS export (.jzip)")
    _add_server(p)
    p.add_argument("study")
    p.add_argument("--out", default="")

    p = sub.add_parser("check-input", help="compare the server's study input with the source's")
    _add_server(p)
    p.add_argument("source_dir")
    p.add_argument("--write-back", action="store_true", help="copy the server's value into the source .jas")
    return ap


def run(args: argparse.Namespace):
    c = args.command
    if c == "check":
        return _srv.check_jatos_study(args.source_dir)
    if c == "build":
        cmap = json.loads(args.component_map) if args.component_map else None
        return _srv.build_jatos_study(args.source_dir, args.out, adopt_from=args.adopt_from,
                                      component_map=cmap, study_title=args.study_title,
                                      seed_from=args.seed_from, new_identity=args.new_identity)
    if c == "check-identity":
        return _srv.check_jatos_study_identity(args.url, args.token, args.source_dir)
    if c == "status":
        return _srv.get_jatos_status(args.url, args.token)
    if c == "studies":
        return _srv.list_jatos_studies(args.url, args.token)
    if c == "url":
        return _srv.get_jatos_study_url(args.url, args.token, args.study_uuid,
                                        batch_id=args.batch_id, worker_type=args.worker_type)
    if c == "batches":
        return _srv.list_jatos_batches(args.url, args.token, args.study)
    if c == "properties":
        return _srv.get_jatos_study_properties(args.url, args.token, args.study)
    if c == "results":
        return _srv.list_jatos_results(args.url, args.token, args.study, batch_id=args.batch_id,
                                       with_run_url=args.with_run_url)
    if c == "export-results":
        return _srv.export_jatos_results(args.url, args.token, args.study, args.out_csv,
                                         state=args.state, batch_id=args.batch_id,
                                         with_run_url=args.with_run_url)
    if c == "export-files":
        return _srv.export_jatos_result_files(args.url, args.token, args.study, args.out_dir,
                                              batch_id=args.batch_id, state=args.state)
    if c == "export-study":
        return _srv.export_jatos_study(args.url, args.token, args.study, args.out)
    if c == "check-input":
        return _srv.check_jatos_study_input(args.url, args.token, args.source_dir,
                                            write_back=args.write_back)
    raise SystemExit(2)


def _failed(result) -> bool:
    if isinstance(result, dict):
        return bool(result.get("isError") or result.get("error")) or result.get("ok") is False
    if isinstance(result, list):
        return any(isinstance(x, dict) and x.get("error") for x in result)
    return False


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = run(args)
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # Windows pipes default to a legacy code page
    except Exception:
        pass
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 1 if _failed(result) else 0


if __name__ == "__main__":
    sys.exit(main())
