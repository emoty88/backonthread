---
metadata:
  internal: "true"
name: collab-reopen
description: Resume completed or archived work. Use when the user invokes collab-reopen.
---

Follow the [shared Collab instructions](../collab-nav/references/shortcuts.md).

For explicit REOPEN requests only, follow the navigator write protocol. Read status and inspect NAME. Use `reopen NAME --expected TARGET_GUARD` with the inspect guard. From the current parent also pass `--parent-expected STATUS_GUARD`. Verify status and recover the checkpoint, decisions, evidence, issues and log. Stop on a held path, closed ancestor or unrelated assignment. Never release, transfer or reopen ancestors implicitly.
