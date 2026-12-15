# Project views

Ask for a view by name in the chat. Combine it with a project or stack for a specific preview, for example “Show STATUS for the illustrations stack.” Each response is a fresh read. Reopen a view after work changes.

| View | Try this |
|---|---|
| REVIEW | Check lifecycle, ownership and time since the last saved event. |
| STACK | Expand checkpoint history and inspect a parent task. |
| STACK ALL | Select another stack to compare its next step. |
| TREE | Select a child project to see its purpose and stacks. |
| ROADMAP | Switch between the current checklist and whole project. |
| HISTORY | Sort checkpoints and expand a return to find its parent. |
| ARTIFACTS | Filter missing or changed deliverables by project. |
| COMPONENTS | Search by origin or type before asking to reuse a file. |
| STATUS | Expand the current checkpoint and inspect progress. |
| HELP | Search for handoff to see which requests change ownership. |

Interactive panels depend on your client. Ask for a local HTML file if you want to open a standalone snapshot in your browser. Markdown summaries work without scripts. An exported snapshot is a private copy of the project at a point in time. Selecting a row never writes state.

## Files the agent reads

- To include descendants in STACK ALL, TREE, COMPONENTS and ARTIFACTS, create backonthread-projects.json in the selected root containing a JSON list such as `["manual", "manual/api", "tools"]`. Each directory is an independent BackOnThread project. The nearest listed ancestor is its parent. The first stack's root goal supplies project purpose. Absolute paths, traversal and symlinks are excluded. Review the list before rendering. There is no automatic discovery.
- Put project milestones in ROADMAP.md and stack queues in stacks/*.md. Start a queue with `# main · Release` for stack main. Use top-level bullets such as `- [x] Draft`, `- [-] Review — Await approval` and `- [ ] Ship`. Indented checklist items add detail. With no explicit active row, the first unchecked stack item is in review. ROADMAP defaults to project milestones if the queue is absent.
- ARTIFACTS reads registered regular files to verify SHA-256. Delivered means matching bytes, Changed means different bytes, Missing includes inaccessible files. The most recent recording stack supplies the task goal. No planned-delivery field exists in schema 1. No file content, preview or opening link is rendered.
- COMPONENTS reads local registrations and the configured descendants. Register with the existing register command. No registry or seed data is installed automatically.

Keep snapshots private. They contain user-entered tasks, checkpoint text and relative file names. Never enter secrets, personal paths or chat transcripts. Use synthetic data for sharing. Multi-project reads are consistent per project only.

The plugin also accepts `--format json` for a snapshot and `--format auto` for portable Markdown. The standalone CLI has its own [view command](components/collab-view/README.md).
