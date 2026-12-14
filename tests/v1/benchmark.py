"""End-to-end hook timings. Synthetic data only, no model or network requests."""

import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from collab.identity import chat_id
from collab.v1.api import run
from collab.v1.store import ROOT, current, record, snapshot, transaction


def measure(root, db, session, count):
    event = json.dumps(
        dict(session_id=session, source="startup", hook_event_name="SessionStart", cwd=str(root))
    )
    times = []
    for _ in range(16):
        start = time.perf_counter()
        raw = subprocess.check_output(
            [sys.executable, "-I", str(ROOT / "hooks/v1_start.py"), "codex", str(db), "BENCH"],
            input=event,
            text=True,
        )
        times.append(round(1000 * (time.perf_counter() - start), 2))
    text = json.loads(raw)["hookSpecificOutput"]["additionalContext"]
    report = dict(
        session=session,
        commits=count,
        first_ms=times[0],
        median_ms=statistics.median(times[1:]),
        p95_ms=sorted(times[1:])[-1],
        chars=len(text),
    )
    if os.environ.get("TOKENIZER_DIR"):
        script = "const enc=require('js-tiktoken').getEncoding('o200k_base');console.log(enc.encode(process.argv[1]).length)"
        report["o200k_base"] = int(
            subprocess.check_output(["node", "-e", script, text], cwd=os.environ["TOKENIZER_DIR"])
        )
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        db = root / "bench.db"
        actor = chat_id("codex", "assigned")
        run(
            db,
            actor,
            "init",
            "BENCH",
            root=folder,
            data=dict(
                goal="Migrate all ten approved projects in order.",
                done="Each registration is verified.",
                next="Verify the next project before continuing.",
            ),
        )
        run(db, actor, "switch", "BENCH", ref="main")
        measure(root, db, "unassigned", 1)
        for n in (28, 1000, 10000):
            with transaction(db, True) as conn:
                b = current(conn, actor)
                data = snapshot(conn, b["tip"])
                for i in range(b["revision"], n):
                    b["tip"] = record(
                        conn,
                        b,
                        data,
                        "Three registrations verified. Existing hooks preserved.",
                        "commit",
                    )
                    b["revision"] += 1
                plan = conn.execute(
                    "EXPLAIN QUERY PLAN SELECT summary FROM commits WHERE id=?", (b["tip"],)
                )
                assert "SEARCH" in plan.fetchone()[3]
            measure(root, db, "assigned", n)
