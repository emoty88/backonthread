# Install BackOnThread

**Upgrading from a monitored installation?** Before replacing the old helper, follow the [upgrade steps](plugins/backonthread/skills/backonthread/references/runtime.md#upgrade-from-an-earlier-version). Existing JSON and SQLite projects keep their format.

## Install with the Skills CLI

Run `npx skills add emoty88/backonthread` in your project. Select your client and project scope. If an older CLI lists multiple skills, select only `backonthread` with `--skill backonthread`. Skip this step if the plugin is already installed.

Ask “BackOnThread, help me set up this project.” To use the personal plugin instead, ask “BackOnThread, install the personal plugin for this client.” Follow the [scope guide](plugins/backonthread/skills/backonthread/references/install.md). Installing the skill alone does not register a marketplace or initialize project state.

The separate standalone CLI installer still provides its navigator and all 18 shortcuts. Install those together using [shared standalone workspaces](INSTALL.md#shared-standalone-workspaces).

## Install the published v1.4.0 through your agent

Open your project in Codex, Claude Code, Google Antigravity or GitHub Copilot and paste this message.

> Install BackOnThread v1.4.0 from https://github.com/emoty88/backonthread. Read INSTALL.md at tag v1.4.0, guide me through setup, then show me STATUS and ROADMAP.

Your agent handles installation. You choose the scope and approve the project files. No Python package or wheel is required.

**For the agent** — Use the v1.4.0 Git tag for these steps. If the project already has BackOnThread or Tasktrail state, [reconnect it](docs/agents.md#reconnect-existing-projects) without reinitializing it.

## 1. Ask where BackOnThread should live

Identify the active client. Ask which clients to set up if unclear. For Google Antigravity and GitHub Copilot use the project skill. Personal marketplace installation is available for Codex and Claude Code. Explain the two choices and wait for the user's selection unless already specified.

- **Personal plugin** — recommended when the user works in many projects. The client registers the BackOnThread marketplace and installs the plugin for this user. Each project is onboarded separately.
- **This project only** — copy the self-contained skill into this project's agent skills folder. No personal marketplace or global settings change. Explain that the skill files can become part of the project's Git history.

Ask which project folder to use, offering the current folder or a disposable practice folder. Never use the plugin source checkout as the target by default. Confirm the intended root and preserve existing instructions and state.

## 2. Inspect before installation

Check Git, the selected client's skill or plugin support and a Python 3.10+ interpreter with fcntl and sqlite3 on Linux or macOS. Use a local filesystem. Explain missing prerequisites and ask before installing other software. Standard mode needs no separate packages, database setup, account credentials or background process.

Read the plugin manifests, [skill](plugins/backonthread/skills/backonthread/SKILL.md) and [helper](plugins/backonthread/skills/backonthread/scripts/backonthread.py) from the same trusted revision. Check for an existing installation and marketplace by name and origin before making changes. Reuse a matching setup. Never overwrite a different marketplace, duplicate a skill, or silently update an existing installation. For an update, show the version difference and use the client's update flow after approval.

## 3. Install the selected option

Run these steps for the user. Use only the requested client and scope. Skip any already completed step. Respect client trust prompts and organization policies. Never change security settings to make installation succeed.

### Personal plugin for Codex

```sh
codex plugin marketplace list
codex plugin list
```

For a new installation run these in order, verifying that the catalog resolves to this repository before installing.

```sh
codex plugin marketplace add https://github.com/emoty88/backonthread.git --ref v1.4.0
codex plugin add backonthread@backonthread-plugins
codex plugin list
```

### Personal plugin for Claude Code

```sh
claude plugin marketplace list
claude plugin list
```

For a new installation run these in order, verifying the origin as above.

```sh
claude plugin marketplace add "https://github.com/emoty88/backonthread.git#v1.4.0" --scope user
claude plugin install backonthread@backonthread-plugins --scope user
claude plugin list
```

### Project-only skill for all four clients

Clone the release into a fresh temporary directory outside the target project. Replace DIR with the chosen temporary path.

```sh
git clone --depth 1 --branch v1.4.0 https://github.com/emoty88/backonthread.git DIR
```

Copy the entire `plugins/backonthread/skills/backonthread/` folder from the reviewed checkout to the appropriate **missing** destination inside the selected project.

| Client | Destination |
|---|---|
| Codex, Google Antigravity, GitHub Copilot CLI or VS Code Copilot | `.agents/skills/backonthread/` |
| Claude Code | `.claude/skills/backonthread/` |

When multiple clients share the same destination, install one copy and verify it in each client.

Refuse symlinked or conflicting destinations. Keep the references, templates, script, runtime directory and credits together. Never copy the entire checkout, a .git directory or any project state. Verify the copied inventory against the source. If personal installation is unavailable, offer this option and wait for approval before switching scope.

## 4. Start using it now

Confirm the personal plugin reports version 1.4.0 or the project skill matches the tagged source. If the version differs, explain the discrepancy before continuing. Locate the installed SKILL.md via the client installation result or the approved project path. Verify that the selected skill can render HELP without writing project data. If the client needs a reload, explain when it will discover the plugin. You can read the installed skill directly to continue setup in this conversation. Distinguish installation on disk from confirmed client discovery.

Follow [SKILL.md](plugins/backonthread/skills/backonthread/SKILL.md) and [interactive project setup](plugins/backonthread/skills/backonthread/references/setup.md). Ask the questions in chat, wait for the user's answers, and create only the approved files. End with a real STATUS and ROADMAP from the chosen project. Never replace this step with a list of commands for the user.

Standard mode preserves existing JSON projects. Review the [runtime guide](plugins/backonthread/skills/backonthread/references/runtime.md) before offering optional startup hooks or SQLite enrollment. Obtain approval for each change. Update all clients before migrating shared projects.

If no local tools or project access are available, explain the missing capability and give the installation message for a client with project access. Do not report success without verification.

For reconnecting or removing BackOnThread, see [agent setup](docs/agents.md).

## Shared standalone workspaces

This optional workflow is for a local checkout shared by clients on the same machine. The plugin instructions above continue to use project-local BackOnThread data. Do not mix stores for the same work. Existing plugin projects should use the plugin to recover their progress. Users of an explicit `collab v1 --database PATH` should keep using that path.

For a **new standalone registry**, clone the tagged source to a stable, private directory. Use Python 3.10 or newer on macOS or Linux. Review the generated links and client hooks before installation.

```sh
git clone --branch v1.4.0 https://github.com/emoty88/backonthread.git backonthread
cd backonthread
./bin/collab install --init GUIDE --client codex --dry-run
./bin/collab install --init GUIDE --client codex
~/.local/bin/collab doctor --client codex
```

This initializes an unassigned main branch for the checkout. Keep its .collab directory private. Never reinitialize a registry to reconnect. To use another project, register its absolute root from an identified session with `collab --project NAME init --root PATH --data FILE_CONTENT`, supplying a JSON object with goal, done and next. Then run the installer from that project. A checkout can serve multiple registered projects.

```sh
~/.local/bin/collab install --dry-run
~/.local/bin/collab install --client claude
~/.local/bin/collab doctor
~/.local/bin/collab view status --format markdown
```

Omit --client to detect local apps, or choose codex, claude, copilot, antigravity or all. Review workspace settings, enable the approved startup hooks and start a new chat. The installer links the 18 shortcuts and navigator into .agents/skills or .claude/skills, leaving unrelated entries in place. Keep generated hooks and symlinks out of shared commits. Doctor checks local files and SQLite integrity. Live discovery and permission to run hooks depend on the host.

Use collab-status to inspect current work and collab-resume to preview another stack. Save a checkpoint before switching clients. Explicitly hand off a held branch to an unassigned chat with collab-handoff, or release and claim available work. Always verify the destination branch, revision and next action. A transfer invalidates the previous writer. See [navigation](skills/collab-nav/references/navigation.md) and [view formats](components/collab-view/README.md).
