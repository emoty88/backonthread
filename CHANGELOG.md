# BackOnThread v1.1.0

- Use the [project skill](INSTALL.md) in Google Antigravity and GitHub Copilot. Both can share a local project with Codex and Claude Code.
- Configure optional startup hooks for per-chat recovery and edit hooks for dashboard activity. The standalone CLI also accepts both clients’ startup events.
- Existing state needs no migration. New client coverage uses simulated events. Live chats in Antigravity and Copilot remain unverified.

## BackOnThread v1.0.0

- Resume nested work across Codex and Claude Code with the portable plugin. Preview nine views without claiming a task.
- Explore branches, reviewed merges, handoffs and queues in the standalone SQLite work history CLI.
- Store plugin projects in `.backonthread/`. [Moving from Tasktrail](docs/agents.md#reconnect-existing-projects) requires a backed-up JSON copy.
