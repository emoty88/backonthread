---
metadata:
  internal: "true"
name: collab-done
description: Complete the current stack. Use when the user invokes collab-done.
---

Follow the [shared Collab instructions](../collab-nav/references/shortcuts.md).

For explicit DONE requests only, follow the navigator write protocol. Use `done -m RESULT --data -` with the current status guard. Supply a checkpoint patch with result, decisions and evidence keyed by stable IDs, remaining issues in blocker and a useful next action. Clear resolved blockers with null. Never invent evidence. DONE authorizes returning one level without merging. Verify the released completed branch with inspect and the parent or unassigned chat with status.
