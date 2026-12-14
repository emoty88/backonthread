PRAGMA user_version = 1;

-- Preserve the IDs used by existing clients. Each root has its own ID space.
CREATE TABLE projects (
    root TEXT PRIMARY KEY NOT NULL, id INTEGER NOT NULL, key TEXT NOT NULL,
    root_uri TEXT NOT NULL, name TEXT, parent TEXT, category TEXT, goal TEXT NOT NULL,
    success_criteria TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL,
    UNIQUE(root,id)
);
CREATE TABLE stacks (
    root TEXT NOT NULL, id INTEGER NOT NULL, project_id INTEGER NOT NULL,
    key TEXT UNIQUE NOT NULL, ordinal INTEGER UNIQUE NOT NULL, status TEXT NOT NULL,
    head_frame_id INTEGER NOT NULL, revision INTEGER NOT NULL CHECK(revision > 0),
    created_at TEXT NOT NULL, PRIMARY KEY(root,id),
    FOREIGN KEY(root,project_id) REFERENCES projects(root,id),
    FOREIGN KEY(root,id,head_frame_id) REFERENCES frames(root,stack_id,id)
        DEFERRABLE INITIALLY DEFERRED,
    FOREIGN KEY(root,id,revision,head_frame_id) REFERENCES checkpoints(root,stack_id,revision,frame_id)
        DEFERRABLE INITIALLY DEFERRED
);
CREATE TABLE frames (
    root TEXT NOT NULL, id INTEGER NOT NULL, stack_id INTEGER NOT NULL, parent_frame_id INTEGER,
    goal TEXT NOT NULL, done_when TEXT NOT NULL, resume_at TEXT NOT NULL, status TEXT NOT NULL,
    result TEXT, created_at TEXT NOT NULL, PRIMARY KEY(root,id), UNIQUE(root,stack_id,id),
    FOREIGN KEY(root,stack_id) REFERENCES stacks(root,id),
    FOREIGN KEY(root,stack_id,parent_frame_id) REFERENCES frames(root,stack_id,id)
);
CREATE TABLE checkpoints (
    root TEXT NOT NULL, id INTEGER NOT NULL, stack_id INTEGER NOT NULL, frame_id INTEGER NOT NULL,
    revision INTEGER NOT NULL, event TEXT NOT NULL, name TEXT, summary TEXT NOT NULL,
    next_action TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY(root,id),
    UNIQUE(root,stack_id,revision), UNIQUE(root,stack_id,name), UNIQUE(root,stack_id,revision,frame_id),
    FOREIGN KEY(root,stack_id,frame_id) REFERENCES frames(root,stack_id,id)
);
CREATE TABLE artifacts (
    root TEXT NOT NULL, id INTEGER NOT NULL, frame_id INTEGER NOT NULL, kind TEXT NOT NULL,
    target_uri TEXT NOT NULL, expected_outcome TEXT NOT NULL, actual_uri TEXT, version_ref TEXT,
    status TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY(root,id),
    FOREIGN KEY(root,frame_id) REFERENCES frames(root,id)
);
CREATE TABLE ownership (
    key TEXT PRIMARY KEY NOT NULL REFERENCES stacks(key),
    chat TEXT UNIQUE NOT NULL, binding TEXT UNIQUE NOT NULL
);
