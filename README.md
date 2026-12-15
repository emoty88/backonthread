# BackOnThread

**Never lose the thread.** Save what you decided, the evidence behind it and the next step. Open a fresh conversation in Codex, Claude Code, Google Antigravity or GitHub Copilot and pick up where you left off.

## Choose a workflow

- **For everyday use**, install the plugin below. It tracks nested tasks and gives you nine project views. The default setup stores progress locally and runs without a background service.
- **For parallel work**, try the [two-chat walkthrough](collab/v1/README.md). The standalone `collab` CLI lets you branch, review changes and merge decisions across sessions. It uses a separate SQLite database. Plugin projects and CLI branches do not sync. See [shared workspaces and 18 shortcuts](INSTALL.md#shared-standalone-workspaces) for local multi-client setup.

Moving from Tasktrail? [Back up and reconnect your project](docs/agents.md#reconnect-existing-projects) before setup.

## Install the plugin through your agent

Open Codex, Claude Code, Google Antigravity or GitHub Copilot in your project and send this message.

> Install BackOnThread v1.2.0 from https://github.com/emoty88/backonthread. Read INSTALL.md at tag v1.2.0, guide me through setup, then show me STATUS and ROADMAP.

**Agents handling installation should follow [INSTALL.md](INSTALL.md).** Codex and Claude Code offer personal plugins. All four clients can use a project skill. Antigravity and GitHub Copilot share one copy in `.agents/skills/backonthread/`. [Release notes](CHANGELOG.md) · [Reconnect an existing project](docs/agents.md#reconnect-existing-projects)

Your agent asks which project to track, what you want to accomplish, and how you'll know it's done. It shows you the proposed files before making changes. You can start with a practice project, bring an existing project, or reconnect one you've already tracked.

The plugin uses a bundled Python helper for saving state and rendering views. You need Git and Python 3.10 or newer with SQLite support on Linux or macOS. Your agent checks these for you. There is no separate package to install or server to run.

## What working together looks like

Imagine you're writing a neighborhood walking guide. Halfway through, someone asks if a footbridge is still open.

| You say | What the agent does |
|---|---|
| “Plan the first walk. We'll finish when a reviewer can follow it.” | Records the goal, completion test and next step on the project roadmap. |
| “CALL Check the footbridge before we finish the route.” | Opens a child task and saves where to return. |
| “CHECKPOINT The map shows a closure. Next, check the city notice.” | Saves the finding and next action for another day. |
| “Where did we stop?” | Recovers the path and checkpoint, even from a fresh chat. |
| “RETURN The bridge is open on weekends. Add that constraint.” | Records the answer and brings you back to the guide. |

A **stack** is one line of work with its nested tasks. You can keep separate stacks for writing and research, or track several projects together. Another conversation can inspect a stack without taking it over. You decide when to hand it off.

![STACK ALL showing two projects and three independent stacks](docs/stack.png)

## Ask for a view

Type a command in chat or ask in your own words. If your agent needs context, say “BackOnThread, show me HISTORY.”

| Ask for | What you can see |
|---|---|
| **STATUS** | Current goal, checklist progress and next action |
| **STACK** | How you got to the current task and where you'll return |
| **STACK ALL** | Independent lines of work across projects |
| **TREE** | Parent projects and their subprojects |
| **ROADMAP** | Project milestones and the current stack's checklist |
| **HISTORY** | Past decisions, checkpoints and completed tasks |
| **ARTIFACTS** | Deliverables and which files have changed or gone missing |
| **COMPONENTS** | Reusable files, their versions and where they came from |
| **HELP** | Searchable examples of what to ask |

![ROADMAP with completed, active and planned work](docs/roadmap.png)

Views are read-only. Depending on the agent, you get an interactive panel, a local HTML snapshot or a Markdown summary. Selecting something in a preview leaves your actual task unchanged.

## What stays with the project

The agent keeps the project brief, roadmap and checklists in ordinary Markdown files. By default, private progress lives in `.backonthread/` inside each project. Back it up with your work and keep it out of version control. BackOnThread has no sync service. Your agent's normal data handling still applies.

[First project](GUIDE.md) · [How the method works](docs/method.md) · [All views](VIEWS.md) · [Agent setup](docs/agents.md) · [Privacy](SECURITY.md) · [Contribute](CONTRIBUTING.md) · [Roadmap](ROADMAP.md) · [Credits](NOTICE.md) · [MIT license](LICENSE)
