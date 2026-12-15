# BackOnThread v1.5.0

- DONE saves the final result, releases a root or resumes the parent of a completed child. REOPEN recovers the saved work. ARCHIVE keeps history available outside everyday navigation.
- STACK, STACK ALL, TREE and REVIEW default to unfinished work. Choose Completed, Archived or All to browse retained history. Filters never change ownership.
- The plugin supports existing JSON and SQLite projects. The standalone CLI uses its own database and checks open child paths, queues and worker assignments before completion.

Upgrade every client sharing a project before using the new commands. Older helpers may reject new history events. Keep a backup before switching versions.

## BackOnThread v1.4.1

The plugin checks ownership and permissions on its shared registry and backup destination. Conflicting chat identities require an explicit session source. The installation guide checks the exact release commit before registering or copying a plugin. Existing projects keep their data format and handoff rules.

Read the [storage requirements](plugins/backonthread/skills/backonthread/references/runtime.md#shared-sqlite-registry) before updating.

## BackOnThread v1.4.0

Startup hooks still identify your chat. Your agent retrieves the saved task separately with `boot`. Ask to check another enrolled project by folder name or ID, or use a known project path. Your current task stays in place.

The standalone dashboard, its HTML report command, the background monitor, login job, edit tracking and automatic overlap warnings are retired. On-demand views, checkpoints, ownership and existing JSON and SQLite data remain available.

**Before upgrading** follow the [migration notes](plugins/backonthread/skills/backonthread/references/runtime.md#upgrade-from-an-earlier-version) if you used monitoring.

## BackOnThread v1.3.1

**Work with AI the way you think.**

The BackOnThread skill now opens with a short explanation of how to save a decision, follow a side question and pick up the task in a new chat. The agent instructions appear under their own heading.

This update leaves skill discovery, commands and saved project data unchanged.

[Installation guide](INSTALL.md)

## BackOnThread v1.3.0

**Work with AI the way you think.**

- Install BackOnThread for one project with `npx skills add emoty88/backonthread`. The Skills CLI shows one skill by default. The standalone navigator and all 18 shortcuts remain available through the standalone installer.
- Ask “BackOnThread, help me set up this project.” Use the installed skill or choose a personal plugin for Codex or Claude Code. Opening a saved view keeps your project unchanged.
- Save what you decided and why, follow a side question and bring the answer back to the task you paused. Open the same project folder in a new chat to see what comes next.
- Both plugin themes now use the BackOnThread logo. The plugin includes setup, privacy and support guides.

See the [installation guide](INSTALL.md) for requirements and setup options.

## BackOnThread v1.2.1

- In an unassigned chat, ask for **NEW docs** to start an independent stack. The standalone CLI now supports `collab new docs` and `collab NEW docs`. Creation and ownership happen together, even when every other stack is held.
- When another chat owns the work and you need to choose, the agent offers an independent stack for a different task, a handoff to continue the same task, waiting, or read-only discussion.
- Existing owners and return points stay intact. If two chats request the same name, only one succeeds. The other stays unassigned.

See the [standalone guide](collab/v1/README.md#start-independent-work) for examples.

## BackOnThread v1.2.0

- Nine compact views share a consistent layout. STACK, STACK ALL and HISTORY share revision labels and timestamps. HELP includes expandable usage examples.
- The standalone CLI can connect Codex, Claude Code, GitHub Copilot and Google Antigravity to one local SQLite registry. It includes 18 collab- shortcuts, incremental client setup, a dry run and installation diagnostics.
- Both interfaces offer HTML, Markdown and JSON snapshots. Existing plugin projects keep their own store. Installing the standalone CLI does not import plugin history.
- Cross-client tests use disposable sessions. Menu visibility and inline rendering depend on the client.

See [installation options](INSTALL.md) before choosing a workflow.

## BackOnThread v1.1.0

- Use the [project skill](INSTALL.md) in Google Antigravity and GitHub Copilot. Both can share a local project with Codex and Claude Code.
- Configure optional startup hooks for per-chat recovery and edit hooks for dashboard activity. The standalone CLI also accepts both clients’ startup events.
- Existing state needs no migration. New client coverage uses simulated events. Live chats in Antigravity and Copilot remain unverified.

## BackOnThread v1.0.0

- Resume nested work across Codex and Claude Code with the portable plugin. Preview nine views without claiming a task.
- Explore branches, reviewed merges, handoffs and queues in the standalone SQLite work history CLI.
- Store plugin projects in `.backonthread/`. [Moving from Tasktrail](docs/agents.md#reconnect-existing-projects) requires a backed-up JSON copy.
