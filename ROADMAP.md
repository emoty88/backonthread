# BackOnThread roadmap

## Stack lifecycle · v1.5.0

- [x] Complete, archive and reopen saved work.
- [x] Filter stack views by lifecycle and review activity on demand.

## Storage, identity and installation checks · v1.4.1

- [x] Enforce private registry and backup permissions.
- [x] Require explicit identity selection on conflict.
- [x] Check the approved commit before installation.

## On-demand recovery · v1.4.0

- [x] Retire the standalone dashboard, monitor, edit tracking and macOS login job.
- [x] Keep startup hooks and retrieve saved text separately with `boot`.
- [x] Look up enrolled projects by name or ID without changing focus.

## Agent plugin

- [x] Install the shared skill through Codex and Claude Code.
- [x] Guide users through project setup in conversation.
- [x] Keep nested tasks, independent stacks, artifacts and components in portable project state.
- [x] Present nine read-only views with interactive and Markdown formats.

## Compact startup and optional monitoring · v1.0.0

- [x] Compact startup and explicit project hook configuration.
- [x] Optional shared SQLite storage with a reversible JSON path.
- [x] Opt-in local activity and file overlap warnings.
- [x] Install the plugin in fresh Codex and Claude Code profiles and verify HELP and read-only recovery.

## Workspace agents · v1.1.0

- [x] Add the project skill and optional startup and edit hooks for Google Antigravity and GitHub Copilot.
- [x] Test session isolation and handoffs using synthetic client events.
- [ ] Verify startup and recovery in live Antigravity and Copilot conversations.

## Work history CLI

- [x] Preserve independent work branches, previews, reviewed merges, queues and a read-only graph.

## Next

- [ ] Explore sharing history between the plugin and the standalone CLI.

- [ ] Extend onboarding tests to more agent versions and conversation flows.
- [ ] Explore project-level summaries across unrelated folders.
- [ ] Evaluate long-term history storage and recovery from large backups.
- [ ] Explore a Windows-compatible locking mechanism.
