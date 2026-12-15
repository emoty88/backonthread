"""Collab work history and local maintenance commands."""

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

from ..identity import chat_id, active_client
from .api import PROPOSALS, run
from .rehearsal import audit, backup, export, rehearse
from .store import require, transaction


def load(value):
    return json.load(sys.stdin) if value == "-" else json.loads(value)


def parser(default_database=None):
    cli = argparse.ArgumentParser(
        prog="collab" if default_database else "collab v1",
        description="Collab 1.0 · work history",
        epilog="Use collab install, collab doctor or collab view COMMAND --format auto.",
    )
    cli.add_argument(
        "--database",
        type=Path,
        default=default_database,
        required=default_database is None,
        help="Select a separate database",
    )
    cli.add_argument("--project", help="Project key. Defaults to deepest matching root.")
    commands = cli.add_subparsers(dest="op", required=True)

    def add(op, desc, write=False, aliases=()):
        cmd = commands.add_parser(
            op, help=desc, description=desc, argument_default=argparse.SUPPRESS, aliases=aliases
        )
        if write:
            cmd.add_argument("--expected", help="Guard from status, or from inspect for handoff or reopen")
            cmd.add_argument(
                "--operation", help="Stable retry ID. Reuse only for an identical request."
            )
            cmd.add_argument("--agent")
            cmd.add_argument("--author")
        return cmd

    cmd = add("init", "Register a project and create main", True)
    cmd.add_argument("--root", default=os.getcwd())
    cmd.add_argument("--parent")
    cmd.add_argument("--title")
    cmd.add_argument(
        "--data", required=True, type=load, help="JSON with goal, done and next, or - for stdin"
    )
    add("projects", "List registered projects").add_argument("--tree", action="store_true")
    for op, desc in [
        ("status", "Recover current work"),
        ("show", "Inspect a commit, tag or branch"),
    ]:
        add(op, desc).add_argument("ref", nargs="?")
    cmd = add("review", "Review stack activity without changing ownership")
    cmd.add_argument("--visibility", choices=("active","completed","archived","all"))
    cmd.add_argument("--all", action="store_true")
    add("inspect", "Inspect ownership before handoff").add_argument("ref")
    add("receipt", "Check a previous operation ID").add_argument("ref")
    add("boot", "Read compact startup context").add_argument("--cwd", default=os.getcwd())
    cmd = add("new", "Create and claim an independent stack from an unassigned chat", True, ("NEW",))
    cmd.set_defaults(op="new")
    cmd.add_argument("name")
    cmd.add_argument("--data", type=load, help="Initial goal, done and next as JSON or - for stdin")
    cmd = add("branch", "List or create work branches", True)
    cmd.add_argument("name", nargs="?")
    cmd.add_argument("--all", action="store_true")
    source = cmd.add_mutually_exclusive_group()
    source.add_argument("--from", dest="start")
    source.add_argument("--orphan", action="store_true")
    cmd.add_argument("--data", type=load)
    cmd = add("switch", "Enter an available branch, return with - or create a detour", True)
    target = cmd.add_mutually_exclusive_group(required=True)
    target.add_argument("ref", nargs="?")
    target.add_argument("-c", "--create")
    cmd = add("done", "Checkpoint, complete and release the current stack", True, ("DONE",))
    cmd.set_defaults(op="done")
    cmd.add_argument("-m", "--message", required=True, help="Final result")
    cmd.add_argument("--data", type=load, help="Final checkpoint patch or - for stdin")
    cmd = add("reopen", "Restore and claim completed or archived work", True, ("REOPEN",))
    cmd.set_defaults(op="reopen")
    cmd.add_argument("ref")
    cmd.add_argument("--parent-expected", help="Current parent guard from status")
    add("release", "Release the reserved path", True)
    add("handoff", "Explicitly transfer a path to this chat", True).add_argument("ref")
    add("archive", "Retain a completed inactive branch", True).add_argument("ref")
    cmd = add("commit", "Record progress", True)
    cmd.add_argument("-m", "--message", required=True)
    cmd.add_argument("--data", type=load, help="Snapshot patch as JSON or - for stdin")
    from .activity import STATES
    cmd.add_argument("--lifecycle", choices=STATES, help="Set the current stack's lifecycle")
    cmd.add_argument("--snooze-until", help="Suppress reminders until an ISO timestamp with timezone, or off")
    cmd = add("tag", "Name a milestone", True)
    cmd.add_argument("name")
    cmd.add_argument("ref", nargs="?")
    cmd = add("diff", "Compare two snapshots")
    cmd.add_argument("ref")
    cmd.add_argument("to", nargs="?")
    for op in sorted(PROPOSALS):
        cmd = add(op, "Review a " + op + " and optionally apply the exact preview", True)
        if op == "merge":
            dest = cmd.add_mutually_exclusive_group(required=True)
            dest.add_argument("ref", nargs="?")
            dest.add_argument("--back", action="store_true")
            cmd.add_argument("--base")
        else:
            cmd.add_argument("ref")
        if op in ("cherry-pick", "revert"):
            cmd.add_argument("--fields", nargs="+")
        cmd.add_argument("--next")
        cmd.add_argument("-m", "--message")
        cmd.add_argument("--apply", help="Review digest from the preview")
        cmd.add_argument("--resolve", type=load, help="JSON of field names and accepted values")
    for op in ("graph", "log"):
        cmd = add(op, "Read paged project graph" if op == "graph" else "Read branch history")
        cmd.add_argument("--limit", type=int, default=50)
        cmd.add_argument("--before", type=int)
        if op == "graph":
            cmd.add_argument("--all", action="store_true")
            cmd.add_argument("--html", action="store_true")
            cmd.add_argument("--fragment", action="store_true")
        else:
            cmd.add_argument("ref", nargs="?")
    cmd = add("queue", "Inspect a queue or advance recorded work", True)
    cmd.add_argument(
        "action",
        nargs="?",
        choices=[
            "list",
            "add",
            "start",
            "pause",
            "resume",
            "next",
            "retry",
            "skip",
            "finish",
            "fail",
        ],
    )
    cmd.add_argument("name", nargs="?")
    for field in ("procedure", "caller", "attempt", "evidence", "item", "reason", "next"):
        cmd.add_argument("--" + field)
    cmd.add_argument("--items", type=load)
    cmd.add_argument("--mode", choices=["manual", "parallel", "sequential"])
    cmd.add_argument("--capacity", type=int)
    for op, desc in [
        ("artifacts", "Inspect branch outputs"),
        ("roadmap", "Read project plan and queues"),
        ("components", "Show component registry"),
        ("legacy", "Inspect original imported records"),
        ("verify", "Check registry integrity"),
        ("export", "Export one project without bindings"),
        ("help", "Find commands and options"),
    ]:
        add(op, desc)
    for op in ("backup", "restore-db"):
        add(op, "Create a fresh verified database copy").add_argument(
            "--to", required=True, type=Path
        )
    add("rehearse", "Convert a legacy backup to a fresh candidate").add_argument(
        "--source", required=True, type=Path
    )
    return cli


def main(argv=None, *, default_database=None):
    cli = parser(default_database)
    opts = vars(cli.parse_args(argv))
    op, path, project = opts.pop("op"), opts.pop("database"), opts.pop("project")
    try:
        if op == "help":
            cli.print_help()
            return
        if op in ("backup", "restore-db"):
            result = backup(path, opts["to"])
        elif op == "rehearse":
            result = rehearse(opts["source"], path)
        elif op in ("verify", "export"):
            with transaction(path) as db:
                result = (
                    audit(db)
                    if op == "verify"
                    else export(db, require(project, "Select --project"))
                )
        else:
            if "limit" in opts:
                require(1 <= opts["limit"] <= 500, "Page size must be 1–500")
            if op == "queue" and opts.get("action") == "list":
                opts.pop("action")
            if op == "branch":
                require(not (opts.get("all") and opts.get("name")), "Use --all only when listing")
                require(
                    opts.get("name") or not any(k in opts for k in ("orphan", "start", "data")),
                    "Provide a new branch name",
                )
            client = active_client()
            if client:
                opts.setdefault("agent", client)
            result = run(path, chat_id(), op, project, **opts)
            if op == "graph" and (opts.get("html") or opts.get("fragment")):
                from .views import render

                print(render(result, fragment=opts.get("fragment", False)))
                return
            if op == "boot":
                print(result)
                return
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (sqlite3.Error, ValueError, KeyError, TypeError, OSError, AttributeError) as exc:
        cli.error(str(exc))
