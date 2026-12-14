-- Collab 1.0 schema. Use only in fresh databases or the verified cutover transaction.
PRAGMA application_id=1129071153;
PRAGMA user_version=2;

CREATE TABLE projects (
    key TEXT PRIMARY KEY, root TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
    parent TEXT, goal TEXT NOT NULL
);
CREATE TABLE branches (
    id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects,
    name TEXT NOT NULL, tip TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>0),
    origin TEXT, fork TEXT, owner TEXT, active INTEGER NOT NULL DEFAULT 0,
    binding TEXT, back TEXT, saved_rev INTEGER, return_to TEXT, archived INTEGER DEFAULT 0,
    UNIQUE(project,id), UNIQUE(project,name),
    CHECK((owner IS NULL)=(binding IS NULL) AND (owner IS NOT NULL OR active=0)),
    CHECK((origin IS NULL)=(fork IS NULL) AND active IN (0,1)),
    CHECK(back IS NULL OR (back<>id AND saved_rev IS NOT NULL AND return_to IS NOT NULL)),
    FOREIGN KEY(project,origin) REFERENCES branches(project,id),
    FOREIGN KEY(project,back) REFERENCES branches(project,id),
    FOREIGN KEY(project,fork) REFERENCES commits(project,id),
    FOREIGN KEY(project,tip) REFERENCES commits(project,id) DEFERRABLE INITIALLY DEFERRED
);
CREATE UNIQUE INDEX one_active_per_chat ON branches(owner) WHERE active=1;
CREATE INDEX by_owner ON branches(owner);
CREATE TABLE previous (actor TEXT PRIMARY KEY, branch TEXT REFERENCES branches);
CREATE TABLE commits (
    seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, project TEXT NOT NULL REFERENCES projects,
    branch TEXT NOT NULL, p1 TEXT, p2 TEXT, source TEXT, kind TEXT NOT NULL,
    message TEXT NOT NULL, author TEXT NOT NULL, agent TEXT NOT NULL,
    created TEXT NOT NULL, snapshot TEXT NOT NULL CHECK(json_valid(snapshot)),
    summary TEXT NOT NULL CHECK(json_valid(summary)), format INTEGER NOT NULL DEFAULT 1,
    UNIQUE(project,id), FOREIGN KEY(project,branch) REFERENCES branches(project,id),
    FOREIGN KEY(project,p1) REFERENCES commits(project,id),
    FOREIGN KEY(project,p2) REFERENCES commits(project,id),
    FOREIGN KEY(project,source) REFERENCES commits(project,id),
    CHECK(p2 IS NULL OR (p1 IS NOT NULL AND p2<>p1)),
    CHECK(id IS NOT p1 AND id IS NOT p2 AND id IS NOT source)
);
CREATE INDEX project_history ON commits(project,seq);
CREATE TRIGGER older_parents BEFORE INSERT ON commits BEGIN
    SELECT CASE WHEN (NEW.p1 IS NOT NULL AND NOT EXISTS(SELECT 1 FROM commits WHERE id=NEW.p1))
      OR (NEW.p2 IS NOT NULL AND NOT EXISTS(SELECT 1 FROM commits WHERE id=NEW.p2))
      THEN RAISE(ABORT,'unknown parent') END;
END;
CREATE TRIGGER immutable_commit BEFORE UPDATE ON commits BEGIN SELECT RAISE(ABORT,'immutable commit'); END;
CREATE TRIGGER retain_commit BEFORE DELETE ON commits BEGIN SELECT RAISE(ABORT,'retained commit'); END;
CREATE TABLE tags (
    project TEXT, name TEXT, target TEXT NOT NULL, PRIMARY KEY(project,name),
    FOREIGN KEY(project,target) REFERENCES commits(project,id)
);
CREATE TABLE receipts (
    operation TEXT PRIMARY KEY, actor TEXT NOT NULL, fingerprint TEXT NOT NULL, result TEXT NOT NULL
);
CREATE TABLE legacy (
    project TEXT REFERENCES projects, stack TEXT PRIMARY KEY, branch TEXT REFERENCES branches,
    data TEXT NOT NULL CHECK(json_valid(data))
);
CREATE TRIGGER keep_legacy BEFORE UPDATE ON legacy BEGIN SELECT RAISE(ABORT,'immutable import'); END;
CREATE TRIGGER retain_legacy BEFORE DELETE ON legacy BEGIN SELECT RAISE(ABORT,'retained import'); END;
CREATE TABLE queues (
    id TEXT PRIMARY KEY, project TEXT, branch TEXT NOT NULL, name TEXT NOT NULL,
    procedure TEXT NOT NULL, mode TEXT NOT NULL DEFAULT 'manual', capacity INTEGER NOT NULL DEFAULT 1,
    state TEXT NOT NULL DEFAULT 'draft', caller TEXT REFERENCES items,
    total INTEGER NOT NULL DEFAULT 0, completed INTEGER NOT NULL DEFAULT 0,
    CHECK(completed BETWEEN 0 AND total),
    UNIQUE(project,name), FOREIGN KEY(project,branch) REFERENCES branches(project,id),
    CHECK(mode IN ('manual','sequential','parallel') AND capacity>0),
    CHECK(state IN ('draft','running','paused','done'))
);
CREATE INDEX branch_queues ON queues(branch,state);
CREATE TABLE items (
    id TEXT PRIMARY KEY, queue TEXT NOT NULL REFERENCES queues, name TEXT NOT NULL,
    position INTEGER NOT NULL, requirements TEXT NOT NULL, criteria TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending', worker TEXT REFERENCES branches, reason TEXT,
    UNIQUE(queue,name), UNIQUE(queue,position),
    CHECK(state IN ('pending','running','skipped','failed','done'))
);
CREATE INDEX worker_items ON items(worker,state);
CREATE TABLE attempts (
    id TEXT PRIMARY KEY, item TEXT NOT NULL REFERENCES items, started TEXT NOT NULL,
    branch TEXT NOT NULL REFERENCES branches, ended TEXT, outcome TEXT, evidence TEXT,
    result TEXT REFERENCES commits(id), reconciliation TEXT
);
CREATE UNIQUE INDEX one_open_attempt ON attempts(item) WHERE ended IS NULL;
CREATE TRIGGER closed_attempt BEFORE UPDATE ON attempts WHEN OLD.ended IS NOT NULL
BEGIN SELECT RAISE(ABORT,'closed attempt'); END;
CREATE TRIGGER keep_attempt BEFORE DELETE ON attempts
BEGIN SELECT RAISE(ABORT,'retained attempt'); END;
CREATE TRIGGER add_item AFTER INSERT ON items BEGIN
    UPDATE queues SET total=total+1 WHERE id=NEW.queue;
END;
CREATE TRIGGER finish_item AFTER UPDATE OF state ON items WHEN NEW.state='done' AND OLD.state<>'done'
BEGIN UPDATE queues SET completed=completed+1 WHERE id=NEW.queue; END;
CREATE TRIGGER completed_item BEFORE UPDATE ON items WHEN OLD.state='done'
BEGIN SELECT RAISE(ABORT,'completed item'); END;
