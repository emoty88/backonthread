"""Read-only stack views for installed clients. All work writes use v1.api."""

from contextlib import contextmanager
from pathlib import Path

from .positions import path
from .store import many, one, snapshot, transaction


class LiveStore:
    version = 2

    def __init__(self, root, database):
        self.root = Path(root).resolve()
        self.path = Path(database).resolve()

    @contextmanager
    def transaction(self, write=False):
        # The monitor uses the same connection for its separate event table.
        with transaction(self.path, write) as db:
            yield View(self.root, db)


class View:
    def __init__(self, root, db):
        self.root, self.con = root, db
        self._branches = None

    def branches(self):
        if self._branches is None:
            self._branches = {}
            for b in many(
                self.con,
                """SELECT b.*,p.root,l.stack FROM branches b
                JOIN projects p ON p.key=b.project LEFT JOIN legacy l ON b.id=l.branch
                ORDER BY (b.name='main') DESC, l.stack IS NULL, b.rowid""",
            ):
                key = (
                    b["project"]
                    if b["name"] == "main"
                    else b["stack"] or f"{b['project']}:{b['name']}"
                )
                key = key.upper()
                if key in self._branches:
                    key += ":" + b["id"].upper()
                self._branches[key] = b
        return self._branches

    def registry(self):
        return {k: b["root"] for k, b in self.branches().items()}

    def owners(self):
        return {
            k: dict(chat=b["owner"] if b["active"] else "reserved", binding=b["binding"])
            for k, b in self.branches().items()
            if b["owner"]
        }

    def load(self, base):
        db = self.con
        p = one(
            db,
            """SELECT p.*,json_extract(l.data,'$.project.category') AS category
            FROM projects p LEFT JOIN legacy l ON p.key=l.stack WHERE p.root=?""",
            str(base),
        )
        project = dict(p, id=1, root_uri=p["root"], status="active")
        state = dict(projects=[project], stacks=[], frames=[], checkpoints=[], artifacts=[])
        for key, b in self.branches().items():
            if b["project"] != p["key"]:
                continue
            sid = len(state["stacks"]) + 1
            head = None
            for node in reversed(path(db, b)):
                data = snapshot(db, node["tip"])
                parent = head
                head = len(state["frames"]) + 1
                state["frames"].append(
                    dict(
                        id=head,
                        stack_id=sid,
                        parent_frame_id=parent,
                        status="open",
                        goal=data["goal"],
                        step=data.get("step"),
                        done_when=data["done"],
                        resume_at=data["next"],
                        result=data.get("result"),
                    )
                )
                for item in data.get("artifacts", {}).values():
                    artifact = {"actual_uri": None, "target_uri": None, **item}
                    state["artifacts"].append(
                        dict(artifact, id=len(state["artifacts"]) + 1, frame_id=head)
                    )
            state["stacks"].append(
                dict(
                    key=key,
                    branch_name=b["name"],
                    id=sid,
                    project_id=1,
                    head_frame_id=head,
                    status="archived" if b["archived"] else "active",
                    revision=b["revision"],
                )
            )
            # Only this branch's own commits. A fresh fork can still share its parent's tip.
            points = many(
                db,
                """SELECT c.seq AS id,c.created AS created_at,c.message AS summary,
                c.kind AS event,json_extract(c.snapshot,'$.next') AS next_action,
                (SELECT min(name) FROM tags WHERE target=c.id) AS name
                FROM commits c WHERE c.branch=? OR c.id=? ORDER BY c.seq""",
                b["id"],
                b["tip"],
            )
            for rev, c in enumerate(points, b["revision"] - len(points) + 1):
                state["checkpoints"].append(dict(c, stack_id=sid, frame_id=head, revision=rev))
        return state
