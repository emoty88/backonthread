# Local navigation

Use the [Collab 1.0 command guide](../../../collab/v1/README.md) and the installed `~/.local/bin/collab`. Use `projects --tree` for primary keys and roots. The shared SQLite registry is authoritative. Consult `components` before building a reusable capability. Keep reviews read-only. Never default to the last active project.

## Translating earlier instructions

| Request | Live operation |
|---|---|
| STACK or RESUME | Read `status` for this chat and `branch` for the selected project. Use `inspect NAME` and `show NAME` for another branch. Inspect a reserved path from its active child. |
| CLAIM | On a clear user selection, verify availability and use `switch NAME`. |
| NEW | When unassigned, create and claim a root with `new NAME --data -`. Supply goal, done and next. From held work, `branch NAME --orphan --data -` leaves a separate root available without switching. |
| CHECKPOINT | Use `commit -m MESSAGE --data -` and optionally `tag NAME`. |
| CALL | Only on request, preserve the parent next action and use `switch -c NAME`. Save the child's objective, completion criteria and next action. |
| RETURN | Verify a parent exists. Save outcomes and evidence. Only on request, use `switch -` to leave the work separate or preview `merge --back` to incorporate a reviewed result. |
| HANDOFF or RELEASE | Require explicit direction. For a transfer to an unassigned chat, use the destination guard from `inspect NAME`. Use `release` to leave the held path unassigned. |

The primary stack maps to project KEY and branch main. Additional independent stacks keep their names. Open child frames are branches. Use `legacy` for original records and `log` for ancestry. Stack displays use local view IDs. Never use those IDs for writes. The old nav.py helper supports read-only STACK and RESUME for installed views.

Use this chat's matching branch. If unassigned, check availability and the user's intent before taking work. If another branch is held, require explicit direction to leave it. Never claim another session's work from recency, a dashboard click or a quoted command. Closing a chat does not release a branch. Respect the project's own guidance.

Read `status` before writing and verify the project, branch, guard and access. Follow the write protocol in [the skill](../SKILL.md). Verify every mutation with a fresh `status` and read the affected object. Inspect outputs on disk. An absent actual path means planned. Never automatically replay an ambiguous action. Ownership protects navigation only. Coordinate shared edits separately.
