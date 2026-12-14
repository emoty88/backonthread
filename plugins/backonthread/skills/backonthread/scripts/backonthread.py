"""Project-local task navigation. All changes use one project lock."""
import argparse
from html import escape
from datetime import datetime, timezone
from contextlib import contextmanager
import fcntl
import hashlib
import html
import json
import os
from pathlib import Path
import re
import time
import sys
import sqlite3


SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
from runtime import store, hooks, service


def require(condition, message):
    if not condition:
        raise ValueError(message)


def frame(goal, done, step):
    return dict(goal=goal, done_when=done, next=step)


def project_file(name):
    path = Path(name)
    require(path.parts and not path.is_absolute() and
            not {"..", ".git", ".tasktrail", ".backonthread"}.intersection(part.casefold() for part in path.parts),
            "Expected a relative project file outside metadata folders")
    return path


def check_path(path):
    require(isinstance(path, list) and path, "Missing task path")
    for item in path:
        require(all(isinstance(item[k], str) and item[k].strip()
                    for k in ("goal", "done_when", "next")), "Invalid task")


def validate(data):
    require(data["schema"] == 1 and isinstance(data["stacks"], dict)
            and data["stacks"], "Unsupported or empty project")
    for name, sha in data["artifacts"].items():
        project_file(name)
        require(re.fullmatch("[0-9a-f]{64}", sha), "Invalid artifact digest")
    owners = set()
    for stack in data["stacks"].values():
        owner = stack["owner"]
        if owner is not None:
            require(re.fullmatch("[0-9a-f]{64}", owner), "Invalid controller")
            require(owner not in owners, "Duplicate controller")
            owners.add(owner)
        history = stack["history"]
        require(isinstance(history, list) and history, "Missing history")
        previous = []
        for index, event in enumerate(history, 1):
            action, path = event["action"], event["path"]
            check_path(path)
            require(event["revision"] == index and isinstance(event["note"], str)
                    and type(event["timestamp"]) is int, "Invalid history")
            if index == 1:
                require(action in ("init", "new") and len(path) == 1, "Missing initial task")
            elif action == "call":
                require(path[:-1] == previous, "Invalid child path")
            elif action == "return":
                require(path == previous[:-1] and event["completed"] == previous[-1],
                        "Invalid return point")
            elif action == "checkpoint":
                require(path == previous[:-1] + [dict(previous[-1], next=path[-1]["next"])],
                        "Checkpoint changed focus")
            else:
                require(action in FIELDS.keys() - READS - {"init", "new"} and path == previous,
                        "Unexpected navigation event")
            previous = path
        require(previous == stack["path"], "Checkpoint mismatch")
        for use in stack["used"]:
            require(data["components"][use["id"]]["version"] == use["version"],
                    "Component pin mismatch")
    for record in data["components"].values():
        require(record["origin"] in data["stacks"], "Unknown origin")
        require(record["file"] in data["artifacts"], "Missing component artifact")
        require(record["sha256"] == data["artifacts"][record["file"]], "Component mismatch")
        require(all(isinstance(record[k], str) for k in
                    ("version", "type", "purpose", "usage", "dependencies", "changes")),
                "Invalid component metadata")


def unique_fields(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate JSON field")
    return result


def load_state(path):
    require(path.is_file() and not path.is_symlink(), "Missing or unsafe state file")
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if store.pointer(data):
        data = json.loads(store.read_record(path, data), object_pairs_hook=unique_fields)
    validate(data)
    return data


def save(path, data):
    validate(data)
    if path.exists() and store.pointer(json.loads(path.read_text())):
        store.update(path, data)
    else:
        store.write_json(path, data)


def digest(root, name):
    target = root / project_file(name)
    require(target.resolve() == target and target.is_file(), "Expected regular project file")
    result = hashlib.sha256()
    with target.open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            result.update(block)
    return result.hexdigest()


def summary(stack, user):
    owner = stack["owner"]
    access = "available" if not owner else "mine" if owner == user else "other"
    return dict(access=access, revision=len(stack["history"]), path=stack["path"],
                checkpoint=next(e for e in reversed(stack["history"]) if e["action"] in
                                ("init", "new", "call", "checkpoint", "return")),
                used=stack["used"])


def startup(data, user):
    """Return a small read-only snapshot without identifiers or other chats' notes."""
    options = []
    for key, stack in data["stacks"].items():
        info = summary(stack, user)
        if info["access"] == "mine":
            path = info["path"]
            point = info["checkpoint"]
            result = dict(stack=key, access="mine", revision=info["revision"], task=path[-1],
                          parents=[dict(goal=f["goal"], next=f["next"]) for f in path[:-1]],
                          checkpoint=point["note"][:360])
            if len(json.dumps(result, ensure_ascii=False)) > 2600:
                return dict(access="mine", revision=info["revision"], needs_resume=True, needs_list=True)
            return result
        if len(options) < 10:
            item = dict(access=info["access"])
            if len(key) <= 80:
                item["stack"] = key
            else:
                item["needs_list"] = True
            if info["access"] == "available":
                item["goal"] = info["path"][-1]["goal"][:72]
            options.append(item)
    return dict(access="unassigned", stacks=options, more=len(data["stacks"])-len(options))


def dashboard(data):
    esc = html.escape
    page = ["""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <title>BackOnThread • Project snapshot</title>
    <style>body{max-width:54rem;margin:auto;padding:2rem;font:17px/1.55 system-ui;
    color:#183439;background:#f4f6f2;overflow-wrap:anywhere}section{background:white;
    border-left:5px solid #007765;padding:1rem 2rem;margin:1rem 0}h2{color:#006656}
    summary{cursor:pointer}code{font-size:.85em}</style><h1>BackOnThread</h1>Project snapshot"""]
    for key, stack in data["stacks"].items():
        page.append(f'<section><h2>{esc(key)}</h2><ol>')
        for item in stack["path"]:
            page.append(f'<li><b>{esc(item["goal"])}</b> · {esc(item["next"])}</li>')
        page.append('</ol><details><summary>History</summary>')
        for e in reversed(stack["history"]):
            page.append(f'<p>#{e["revision"]} {esc(e["action"])} · {esc(e["note"])}</p>')
        page.append('</details></section>')
    page.append('<h2>Artifacts</h2>')
    for name, sha in data["artifacts"].items():
        page.append(f'<p>{esc(name)}<br><code>{esc(sha)}</code></p>')
    return "".join(page) + "</html>"


def navigate(a, root, data, user):
    stacks = data["stacks"]
    key, op = a.stack, a.command
    if op == "list":
        return {k: summary(v, user) for k, v in stacks.items()}
    if op == "dashboard":
        return dashboard(data)
    if op == "find":
        return {k: v for k, v in data["components"].items()
                if a.query.casefold() in (k + " " + v["purpose"]).casefold()}
    if op == "verify":
        require(digest(root, a.file) == data["artifacts"][a.file], "Digest mismatch")
        return {"verified": a.file}
    if op == "resume":
        return summary(stacks[key], user)

    require(user, "Provide --session or a stable session environment variable")
    note = ""
    if op in ("init", "new"):
        require(key not in stacks, "Stack exists")
        stacks[key] = dict(owner=user, path=[frame(a.goal, a.done, a.next)],
                           history=[], used=[])
        note = a.goal
    s = stacks[key]
    path = s["path"]
    if op not in ("init", "new"):
        require(a.revision == len(s["history"]), "Stale revision. Resume first.")
        if op == "handoff":
            require(s["owner"] and s["owner"] != user, "Expected another owner")
            s["owner"] = user
        elif op == "claim":
            require(not s["owner"], "Already controlled")
            s["owner"] = user
        else:
            require(s["owner"] == user, "Session does not control this stack")
    if op == "release":
        s["owner"] = None
    elif op == "checkpoint":
        note = a.summary
        path[-1]["next"] = a.next
    elif op == "call":
        note = a.goal
        path.append(frame(a.goal, a.done, a.next))
    elif op == "return":
        require(len(path) > 1, "Already at root")
        note = a.result
        completed = path.pop()
    elif op in ("artifact", "register"):
        sha = digest(root, a.file)
        files = data["artifacts"]
        require(files.get(a.file, sha) == sha, "Use a new path for changed content")
        files[a.file] = sha
        note = a.file
        if op == "register":
            require(a.id not in data["components"], "Component exists")
            data["components"][a.id] = dict(origin=key, file=a.file, sha256=sha,
                version=a.version, purpose=a.purpose, usage=a.usage, type=a.type,
                dependencies=a.dependencies, changes=a.changes, derived_from=a.source)
            note = a.id
    elif op == "use":
        record = data["components"][a.id]
        require(digest(root, record["file"]) == record["sha256"], "Component changed")
        s["used"].append(dict(id=a.id, version=record["version"]))
        note = a.id
    event = dict(revision=len(s["history"]) + 1, action=op, note=note,
                 path=[item.copy() for item in path], timestamp=int(time.time()))
    if op == "return":
        event["completed"] = completed
    s["history"].append(event)
    return summary(s, user)


READS = {"instructions", "resume", "list", "find", "verify", "dashboard"}


FIELDS = {
    "init": "goal done next", "new": "goal done next", "resume": "", "list": "",
    "checkpoint": "summary next", "call": "goal done next", "return": "result",
    "handoff": "", "release": "", "claim": "", "artifact": "file", "verify": "file",
    "register": "id file version purpose usage", "find": "", "use": "id",
    "dashboard": "", "instructions": "client"
}


def milestones(path, queue=False):
    """Read top-level milestones, retaining nested updates as supporting text."""
    if path.resolve() != path or not path.is_file():
        return []
    rows = []
    markers = {'✅': 0, '[x]': 0, '[X]': 0, '🟡': 1, '[-]': 1, '⬜': 2, '[ ]': 2}
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        match = re.match(r'^(\s*)[-*] (✅|🟡|⬜|\[[ xX-]\])\s+(.+)', raw)
        if not match:
            continue
        indent, mark, text = match.groups()
        text = re.sub(r'\[([^]]+)\]\([^)]+\)', r'\1', text).replace('`', '')
        if indent:
            if rows:
                rows[-1][2] = (rows[-1][2] + ' ' + mark + ' ' + text).strip()
            continue
        title, _, note = text.replace(' · ', ' — ', 1).partition(' — ')
        rows.append([title, markers[mark], note])
    if queue and not any(row[1] == 1 for row in rows):
        for row in rows:
            if row[1] == 2:
                row[1] = 1
                break
    return rows


ERRORS = (sqlite3.Error, OSError, ValueError, TypeError, IndexError, KeyError, AttributeError,
          OverflowError, RuntimeError)


def projects(root):
    """Opt-in descendants only. Never search surrounding directories."""
    yield ".", root
    config = root / "backonthread-projects.json"
    if not config.is_file() or config.is_symlink():
        return
    try:
        paths = json.loads(config.read_text())
        if not isinstance(paths, list):
            raise ValueError
        for name in sorted(set(paths)):
            path = Path(name)
            if (not path.parts or path.is_absolute() or ".." in path.parts
                    or str(path) != name or (root / path).resolve() != root / path):
                continue
            yield name, root / path
    except ERRORS:
        yield "Invalid project list", None


def read(root, lock, load_state):
    directory = root / ".backonthread"
    state = directory / "state.json"
    if directory.is_symlink() or state.is_symlink() or not state.is_file():
        raise ValueError
    with lock(directory, True):
        return load_state(state)


def inventory(root, data, digest, project):
    rows = []
    origins = {}
    for key, s in data["stacks"].items():
        for event in s["history"]:
            if event["action"] in ("register", "artifact"):
                name = event["note"]
                if event["action"] == "register":
                    name = data["components"][name]["file"]
                origins[name] = key, event["path"][-1]["goal"]
    for name, sha in data["artifacts"].items():
        if Path(name).is_absolute() or ".." in Path(name).parts:
            continue
        try:
            status = "Delivered" if digest(root, name) == sha else "Changed"
        except ERRORS:
            status = "Missing"
        stack, goal = origins.get(name, ("Unknown", "Recorded file"))
        rows.append(dict(key=json.dumps([project, name]), path=name, group=status,
                         status=status, goal=goal, stack=stack, kind="SHA-256", version=sha))
    return rows


def timeline(stack):
    return [dict(revision=e["revision"], event=e["action"], summary=e["note"],
                 name=e.get("completed", e["path"][-1])["goal"],
                 next_action=e["path"][-1]["next"],
                 created_at=datetime.fromtimestamp(e["timestamp"], timezone.utc).isoformat())
            for e in stack["history"]]


def collect(root, selected, user, mode, lock, load_state, summary, digest):
    result = dict(projects={}, stacks={}, events={}, files={}, catalog=[], missing=[],
                  home=None, queue=[], plan=[])
    if mode == "HELP":
        return result
    many = mode in ("TREE", "STACK ALL", "ARTIFACTS", "COMPONENTS")
    for project, folder in (projects(root) if many else [(".", root)]):
        parent = next((str(p) for p in Path(project).parents
                       if str(p) in result["projects"]), None)
        entry = dict(name="Current project" if project == "." else Path(project).name,
                     parent=parent, stacks=[], goal="Unavailable")
        result["projects"][project] = entry
        try:
            if folder is None:
                raise ValueError
            data = read(folder, lock, load_state)
            stacks = data["stacks"]
            entry["goal"] = next(iter(stacks.values()))["path"][0]["goal"]
            if project == "." and selected is not None and selected not in stacks and mode in (
                    "STACK", "STACK ALL", "HISTORY", "STATUS", "ROADMAP"):
                result["missing"].append("Selected stack")
            if mode == "ARTIFACTS":
                result["files"][project] = inventory(folder, data, digest, project)
                continue
            if mode == "COMPONENTS":
                for key, c in data["components"].items():
                    if Path(c["file"]).is_absolute():
                        continue
                    result["catalog"].append(dict(
                        id=key if project == "." else f"{project} · {key}",
                        origin=f'{project} · {c["origin"]}', location=c["file"],
                        dependencies=[c["dependencies"]], type=c["type"], usage=c["usage"],
                        changes=c["changes"], purpose=c["purpose"], version=c["version"]))
                continue
            for key, stack in stacks.items():
                view = summary(stack, user)
                access = {"mine": "This chat", "other": "Other chat",
                          "available": "Available"}[view["access"]]
                entry["stacks"].append((key, access))
                if mode == "TREE":
                    continue
                label = key if project == "." else f"{project} · {key}"
                while label in result["stacks"]:
                    label += " ·"
                if project == "." and (key == selected if selected is not None else access == "This chat"):
                    result["home"] = label
                path = view["path"]
                point = view["checkpoint"]
                events = timeline(stack)
                result["events"][label] = events
                result["stacks"][label] = dict(
                    project=project, title=path[-1]["goal"], access=access,
                    path=" › ".join(item["goal"] for item in path), rev=view["revision"],
                    next=path[-1]["next"], name=f'r{point["revision"]} · {point["action"]}',
                    summary=point["note"], history=[f'{e["revision"]} · {e["summary"] or e["event"]}'
                                                     for e in reversed(events)])
        except ERRORS:
            result["missing"].append(project)
    if mode in ("ROADMAP", "STATUS"):
        try:
            result["plan"] = milestones(root / "ROADMAP.md")
            folder = root / "stacks"
            if result["home"] and folder.is_dir() and not folder.is_symlink():
                for path in sorted(folder.glob("*.md")):
                    if path.is_symlink() or not path.is_file():
                        continue
                    with path.open(encoding="utf-8") as stream:
                        heading = stream.readline().strip().split(" · ")[0]
                    if heading == "# " + result["home"]:
                        result["queue"] = milestones(path, True)
                        break
        except ERRORS:
            result["missing"].append("Checklist")
    return result


MODES = {
    "STACK": ("compact", "Inspect a saved path and next action"),
    "STACK ALL": ("tree", "Explore stacks by project"),
    "TREE": ("projects", "Preview project hierarchy and purpose"),
    "ROADMAP": ("roadmap", "Compare stack and project milestones"),
    "HISTORY": ("history", "Sort checkpoints and return points"),
    "ARTIFACTS": ("artifacts", "Filter recorded files by project and status"),
    "COMPONENTS": ("components", "Filter reusable components by origin and type"),
    "STATUS": ("status", "Check objective, progress and next action"),
    "HELP": ("help", "Search commands and examples"),
}
GOALS = dict(instructions="Show agent setup guidance", init="Initialize a project", new="Start an independent stack",
             resume="Read the saved position", list="List local stacks",
             checkpoint="Save progress", call="Enter a child", **{"return": "Return findings"},
             release="Leave a stack available", claim="Control an available stack",
             handoff="Switch controller after approval", artifact="Record a file hash",
             verify="Check file integrity", register="Register a component",
             find="Search the catalog", use="Pin a verified component",
             dashboard="Generate an HTML report")


def guide(fields, reads):
    groups = [[[name, label, "Preview only", name, "Read-only"]
               for name, (_, label) in MODES.items()], [], []]
    examples = {
        "init": "Set up BackOnThread for this project",
        "new": "Start an independent stack called docs for the user guide",
        "resume": "Resume the main stack", "list": "List the stacks in this project",
        "checkpoint": "Checkpoint the approved draft. Next, verify the examples.",
        "call": "CALL Check the examples. Finish when each example runs.",
        "return": "RETURN All examples passed. Continue the release review.",
        "handoff": "Hand off main to this chat after showing me its current task",
        "release": "Release my current stack", "claim": "Claim the available docs stack",
        "artifact": "Record guide.md as a deliverable", "verify": "Verify guide.md",
        "register": "Register guide.md as version 1 of the review checklist",
        "find": "Find components for review", "use": "Use the review checklist here",
        "dashboard": "Show the project dashboard", "instructions": "Show the agent setup notes",
    }
    for cmd in fields:
        group = 2 if cmd in ("handoff", "release", "claim", "new") else 1
        groups[group].append([cmd.upper(), GOALS[cmd], "Ask your agent in chat.",
                              examples[cmd], "Read-only" if cmd in reads else "Changes state"])
    return groups


def branches(s, projects_only, parent=None):
    out = []
    for key, project in s["projects"].items():
        if project["parent"] != parent:
            continue
        title = escape(project["name"])
        children = branches(s, projects_only, key)
        if projects_only:
            out.append(f'<button data-p="{escape(key)}">{title}</button>')
            if children:
                out.append('<details open><summary>Subprojects</summary>' + children + '</details>')
        else:
            out.append(f'<details open data-start><summary>{title}</summary>')
            for label, item in s["stacks"].items():
                if item["project"] == key:
                    style = {"This chat": "mine", "Other chat": "other"}.get(item["access"], "")
                    out.append(f'<button data-k="{escape(label)}" class="{style}">'
                               f'{escape(label)}<small>{item["access"]}</small></button>')
            out.append(children + '</details>')
    return "".join(out)


def markdown(mode, s, groups, scopes):
    lines = ["# " + mode, "Read-only snapshot"]
    def line(*values):
        text = " · ".join(str(v) for v in values if v)
        lines.append("- " + re.sub(r"([\\`*_{}\[\]<>|])", r"\\\1", " ".join(text.split())))
    if s["missing"]:
        line("Unavailable", *s["missing"])
    if mode == "HELP":
        for group in groups:
            for cmd, label, note, example, access in group:
                line(cmd, label, access, note)
                lines.append("  `" + example + "`")
    elif mode == "TREE":
        for key, p in s["projects"].items():
            line(key, p["name"], "Parent " + (p["parent"] or "none"), p["goal"])
            for stack in p["stacks"]:
                line(*stack)
    elif mode == "ROADMAP":
        for title, note, rows in scopes:
            line(title, note)
            for name, status, detail in rows:
                line(["Done", "In progress", "Planned"][status], name, detail)
            if not rows:
                line("No milestones recorded")
    elif mode == "COMPONENTS":
        for c in s["catalog"]:
            line(c["id"], c["type"], c["version"], c["origin"], c["purpose"],
                 c["usage"], c["location"], *c["dependencies"], c["changes"])
    elif mode == "ARTIFACTS":
        for key, rows in s["files"].items():
            for item in rows:
                line(key, item["path"], item["status"], item["stack"], item["goal"], item["version"])
    else:
        if not s["home"]:
            line("No selection. Ask to preview a stack by name")
        for key, row in s["stacks"].items():
            if mode != "STACK ALL" and s["home"] != key:
                if not s["home"]:
                    line(key, row["access"])
                continue
            line(key, row["access"], row["path"], row["name"], row["summary"])
            line("Next", row["next"])
            if mode == "STATUS":
                line(progress(s["queue"]))
            elif mode == "HISTORY":
                for e in reversed(s["events"][key]):
                    line(e["revision"], e["created_at"], e["event"], e["name"], e["summary"],
                         "Parent return point" if e["event"] == "return" else "Next", e["next_action"])
            else:
                for note in row["history"]:
                    line(note)
    if len(lines) == 2:
        line("No records")
    return "\n\n".join(lines)


def progress(rows):
    return (f"{sum(r[1] == 0 for r in rows)} of {len(rows)} complete"
            if rows else "No stack checklist")


def payload(value):
    # Parse as JSON so keys such as __proto__ remain ordinary data.
    return "JSON.parse(" + json.dumps(json.dumps(value)).replace("<", "\\u003c") + ")"


def counts(s, directory):
    projects = len(s["projects"])
    stacks = len(s["stacks"])
    label = f"{projects} project" + ("s" if projects != 1 else "")
    if not directory:
        label += f" · {stacks} stack" + ("s" if stacks != 1 else "")
    return label


def render(mode, s, fmt, fields, reads):
    if mode not in MODES:
        raise ValueError("Choose " + ", ".join(MODES))
    template = MODES[mode][0]
    groups = guide(fields, reads) if mode == "HELP" else []
    stacks = s["stacks"]
    home = s["home"] or "No selection"
    while not s["home"] and home in stacks:
        home += " ·"
    current = stacks.get(home, dict(title="No stack selected", access="Unassigned",
        path="Choose a stack to preview", rev="—", name="No checkpoint", summary="",
        next="Ask to preview a stack by name", history=[]))
    scopes = [[home, current["next"], s["queue"]], ["Project", "Project milestones", s["plan"]]]
    if fmt == "markdown":
        return markdown(mode, s, groups, scopes)
    values = {}
    if mode in ("STACK", "STACK ALL", "TREE"):
        directory = mode == "TREE"
        data = s["projects"] if directory else {**stacks, home: current}
        values.update(DATA=payload(dict(data=data, home="." if directory else home)),
                      COUNT=counts(s, directory), HOME=escape(home), FOCUS="Current project",
                      TREE=branches(s, directory) if mode != "STACK" else "")
    elif mode == "STATUS":
        values = dict(KEY=escape(home), REV=escape(str(current["rev"])), TITLE=escape(current["title"]),
                      GOAL=escape(current["path"]), NEXT=escape(current["next"]),
                      NAME=escape(current["name"]), SUMMARY=escape(current["summary"]),
                      COUNT=progress(s["queue"]), SEGMENTS="".join(
                          '<span class="pending"></span>' if r[1] else '<span></span>'
                          for r in s["queue"]))
    elif mode == "ROADMAP":
        values["VIEWS"] = payload(scopes)
    else:
        values["DATA"] = payload({"HELP": groups, "COMPONENTS": s["catalog"],
            "ARTIFACTS": dict(data=s["files"], unavailable=s["missing"]),
            "HISTORY": dict(data=s["events"], home=home)}[mode])
    source = (SKILL / "views" / (template + ".html")).read_text(encoding="utf-8")
    # Supply local decorative glyphs in place of the host icon library.
    icons = {"layers": "▤", "folder-tree": "⌘", "network": "◇", "milestone": "◆",
             "history": "↶", "files": "▧", "blocks": "▦", "activity": "∿",
             "book-open": "☰", "eye": "◉"}
    source = re.sub(r'<i data-lucide="([a-z-]+)" aria-hidden="true"></i>',
                    lambda m: '<span aria-hidden="true">' + icons.get(m[1], "") + '</span>',
                    source)
    body = re.sub(r"@@([A-Z]+)@@", lambda match: values[match[1]], source)
    if s["missing"] and mode != "ARTIFACTS":
        body = '<p role="status">Unavailable · ' + escape(", ".join(s["missing"])) + '</p>' + body
    body = """<style>
.viz-dotted-background{color-scheme:light dark;overflow-wrap:anywhere}
.viz-dotted-background *{box-sizing:border-box;min-width:0}
.viz-dotted-background :focus-visible{outline:3px solid light-dark(#045ec5,#80caff);outline-offset:-3px}
@media(max-width:500px){.viz-dotted-background :is(header,footer,nav){flex-wrap:wrap}}
</style>""" + body
    if fmt == "inline":
        return body
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>BackOnThread · {mode}</title><body>{body}</body></html>"""


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--stack")
    parser.add_argument("--session", default=next((os.environ[k] for k in
        ("BACKONTHREAD_SESSION", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_SESSION_ID") if os.getenv(k)), ""))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("storage").add_argument("mode", choices=("sqlite", "json"))
    commands.add_parser("backup").add_argument("target", type=Path)
    commands.add_parser("boot", help="Preview this session without claiming a stack")
    service.add_commands(commands)
    for name in ("hook", "hook-config", "edit-hook"):
        sub = commands.add_parser(name)
        sub.add_argument("client", choices=hooks.CLIENTS)
        if name == "edit-hook":
            sub.add_argument("phase", nargs="?", choices=("before", "after"))
        if name == "hook-config":
            sub.add_argument("--edits", action="store_true")
    view = commands.add_parser("view", help="Read-only project visualization")
    view.add_argument("mode", nargs="+", help="View name, e.g. STACK ALL or HELP")
    view.add_argument("--format", choices=("html", "inline", "markdown"), default="html")
    for name, fields in FIELDS.items():
        sub = commands.add_parser(name)
        for field in fields.split():
            sub.add_argument(field, choices=hooks.CLIENTS if field == "client" else None)
        if name not in READS | {"init", "new"}:
            sub.add_argument("-r", "--revision", type=int, required=True)
        if name == "handoff":
            sub.add_argument("--confirm", action="store_true", required=True)
        if name == "register":
            sub.add_argument("--type", default="template")
            sub.add_argument("--dependencies", default="none")
            sub.add_argument("--changes", default="initial")
            sub.add_argument("--source", help="source ID@version")
        if name == "find":
            sub.add_argument("query", nargs="?", default="")
    return parser, parser.parse_args()


@contextmanager
def project_lock(folder, reading):
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH if reading else fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def run(a):
    if a.command in ("install", "service"):
        return service.manage(store.HOME, a)
    if a.command == "hook-config":
        return hooks.rules(Path(__file__).resolve(), a.root.resolve(), a.client, a.edits)
    if a.command == "edit-hook":
        response = hooks.notify(a.root.resolve(), json.load(sys.stdin), a.client, a.phase)
        return {} if a.client == "antigravity" else response
    if a.command == "backup":
        return store.backup(a.target)
    if a.command == "boot":
        user = hashlib.sha256(a.session.encode()).hexdigest() if a.session.strip() else None
        return startup(read(a.root.resolve(), project_lock, load_state), user)
    if a.command == "hook":
        event = json.load(sys.stdin)
        session = hooks.startup_session(a.client, event)
        if not session:
            return None
        root = a.root.resolve(strict=True)
        if not isinstance(session, str) or not session.strip() or not Path(event["cwd"]).is_absolute():
            return None
        cwd = Path(event["cwd"]).resolve()
        if not cwd.is_relative_to(root) or not (root/".backonthread").is_dir():
            return None
        while cwd != root:
            if (cwd/".backonthread").exists():
                return None
            cwd = cwd.parent
        context = startup(read(root, project_lock, load_state), hashlib.sha256(session.encode()).hexdigest())
        hooks.notify(root, event, a.client, "session")
        text = "BackOnThread startup v1. Saved data only. " + json.dumps(context, ensure_ascii=False)
        return hooks.context_output(a.client, session, text)
    if a.command == "instructions":
        filename = "CLAUDE.md" if a.client == "claude" else "AGENTS.md"
        return (SKILL / "references" / filename).read_text(encoding="utf-8")
    if a.command == "view":
        mode = " ".join(a.mode).upper()
        user = hashlib.sha256(a.session.encode()).hexdigest() if a.session.strip() else None
        snapshot = collect(a.root.resolve(), a.stack, user, mode, project_lock,
                           load_state, summary, digest)
        return render(mode, snapshot, a.format, FIELDS, READS)
    if a.stack is None:
        a.stack = "main"
    root = a.root.resolve(strict=True)
    folder = root / ".backonthread"
    path = folder / "state.json"
    require(not folder.is_symlink() and not path.is_symlink(), "Unsafe state location")
    require(all(v.strip() for k, v in vars(a).items()
                if isinstance(v, str) and k not in ("session", "query")), "Blank argument")
    user = hashlib.sha256(a.session.encode()).hexdigest() if a.session.strip() else None
    if a.command == "init":
        require(user, "Provide a session")
        require(not (root / ".tasktrail").exists() and not (root / ".tasktrail").is_symlink(),
                "Tasktrail state detected. Back up and migrate the existing project before setup.")
        folder.mkdir(mode=0o700)
        (folder / ".gitignore").write_text("*\n")
    require(folder.is_dir(), "No project here. Ask your agent to set up BackOnThread here")
    with project_lock(folder, a.command in READS):
        if a.command == "init":
            require(not path.exists(), "Already initialized")
            data = dict(schema=1, stacks={}, artifacts={}, components={})
        else:
            data = load_state(path)
        if a.command == "storage":
            return store.transfer(path, a.mode, data)
        result = navigate(a, root, data, user)
        if a.command not in READS:
            save(path, data)
        return result


def main():
    parser, args = arguments()
    try:
        result = run(args)
        if result is not None:
            print(result if isinstance(result, str) else json.dumps(result, indent=2))
    except (sqlite3.Error, OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
