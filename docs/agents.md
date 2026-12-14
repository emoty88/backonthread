# Working with coding agents

Use [INSTALL.md](../INSTALL.md) for first-time setup. Codex and Claude Code offer the personal plugin `backonthread@backonthread-plugins`. Google Antigravity and GitHub Copilot use the project skill. All four clients can work with the same local project and checkpoint format.

For [Antigravity](https://antigravity.google/docs/hooks/) and [GitHub Copilot](https://docs.github.com/en/copilot/reference/hooks-reference), optional workspace hooks supply a per-chat session prefix. In [VS Code](https://code.visualstudio.com/docs/agent-customization/hooks), use the Copilot harness. Support covers local Unix workspaces. A cloud agent cannot recover state from your laptop.

## Optional startup, storage and monitoring

Read the [local runtime guide](../plugins/backonthread/skills/backonthread/references/runtime.md) for compact startup and optional storage. Before moving a SQLite project, stop monitoring, back up the registry and switch the project to JSON. Remove any BackOnThread hooks pointing to the old installation before deleting it.

## Start a new conversation

Ask “BackOnThread, show me STACK ALL for this project.” Then ask to preview a stack by name. Verify the goal, progress and next step. If another chat still owns it, keep the preview read-only until you decide to transfer control.

If the agent doesn't recognize BackOnThread, ask it to check installed plugins and reload or open a new session. For a project-only installation, check that the project's skills folder is trusted and includes the whole BackOnThread skill. The optional project instruction block helps the agent recognize short requests such as STATUS. Use the full name “BackOnThread” to disambiguate other tools.

## Reconnect existing projects

For an existing BackOnThread project, preview the saved stack without initializing it again.

### Moving from Tasktrail v0.5.0

1. Stop writers and the old monitor. Back up the project and any SQLite registry. For SQLite projects, use the old helper to run `storage json` and verify `resume` before copying. A SQLite pointer alone cannot restore a project.
2. In a private copy of the project, copy the complete `.tasktrail/` folder to `.backonthread/` only if the target is absent. Keep the original safe. If present, copy `tasktrail-projects.json` to `backonthread-projects.json` and check each child project separately. Keep both state folders out of Git.
3. Use the new plugin to run `list`, preview each stack with `resume` and run `verify FILE` for each registered artifact. Compare goals, revisions and checkpoints. If anything differs, stop and reopen the original with the old helper.
4. Review instructions and replace old hooks before resuming writes. Use only one plugin for the project. The standalone work history CLI has a different format.

## Update or remove

The installation instructions pin the marketplace to a release tag. To upgrade, ask the agent to review the new release’s INSTALL.md, confirm the new tag with you and update the marketplace reference and plugin together. Refreshing the old tag alone keeps the old version. For a project-only skill, review local edits before replacing the skill from the new revision. Verify HELP, then preview the existing project. Keep backups private.

Before removing the plugin, disable any BackOnThread login job and monitoring, remove its hooks and return SQLite projects to JSON if you want portable copies. To remove it, disable or uninstall BackOnThread in the client that installed it, or remove only the approved project skill folder. Remove only the BackOnThread block from shared instructions. State, documents and snapshots remain local until separately removed. Restoring the skill reconnects them.
