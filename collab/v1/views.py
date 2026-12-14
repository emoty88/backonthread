"""Read a bounded page, retaining parent IDs across page boundaries."""

import json

from .positions import public
from .store import ROOT, dump, many, require


def graph(db, key, actor, options):
    limit = options.get("limit", 50)
    require(1 <= limit <= 500, "Page size must be 1–500")
    rows = many(
        db,
        """SELECT seq,id,p1,p2,source,branch,message,created,author,agent,kind,snapshot
                      FROM commits WHERE project=? AND seq<? ORDER BY seq DESC LIMIT ?""",
        key,
        options.get("before") or 2**63 - 1,
        limit + 1,
    )
    before = rows[limit - 1]["seq"] if len(rows) > limit else None
    rows = rows[:limit]
    for row in rows:
        row["snapshot"] = json.loads(row["snapshot"])
    branches = [
        public(r, actor)
        for r in db.execute("SELECT * FROM branches WHERE project=? ORDER BY name!='main',name", (key,))
    ]
    queues = many(
        db,
        """SELECT q.name,q.state,q.mode,q.branch,count(i.id) AS total,
                      sum(i.state='done') AS done FROM queues q LEFT JOIN items i ON i.queue=q.id
                      WHERE q.project=? GROUP BY q.id""",
        key,
    )
    tags = many(db, "SELECT name,target FROM tags WHERE project=?", key)
    return dict(project=key, branches=branches, commits=rows, queues=queues, tags=tags, before=before)


def render(data, fragment=False, server=False):
    template = (ROOT / "components/collab-view/v1.html").read_text()
    payload = dict(projects=data if isinstance(data, list) else [data], server=server)
    html = template.replace("@@GRAPH@@", dump(payload).replace("<", r"\u003c"))
    if fragment:
        return html
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Collab · Work history</title><body style="margin:0">' + html + "</body></html>"
    )
