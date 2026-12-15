# Install BackOnThread

**Upgrading from a monitored installation?** Before replacing the old helper, follow the [upgrade steps](plugins/backonthread/skills/backonthread/references/runtime.md#upgrade-from-an-earlier-version). Existing JSON and SQLite projects keep their format.

## Verify the release before installation

Obtain the full 40-character commit ID for v1.5.0 from an independently trusted release record, such as the approved [release notes](https://github.com/emoty88/backonthread/releases/tag/v1.5.0) or your organization's pin. Set `BACKONTHREAD_COMMIT` to that value. Never derive it from the downloaded checkout, a moving branch or the current tag target. Stop if the trusted ID is unavailable or differs. Review these commands before running them.

Choose a new stable absolute path outside the project under a private directory you own. Set `BACKONTHREAD_DIR` to that path. Keep the checkout in place for a local marketplace. Run this block in one shell, then use that shell for the selected install command. The checkout must remain unmodified until installation completes.

```sh
check_backonthread_pin() (
    expected=${BACKONTHREAD_COMMIT:?Missing approved release commit}
    dir=${BACKONTHREAD_DIR:?Missing checkout path}
    case "$expected" in *[!0-9a-f]*) exit 1 ;; esac
    test "${#expected}" -eq 40 || exit 1
    case "$dir" in /*) ;; *) exit 1 ;; esac
)
verify_backonthread() (
    check_backonthread_pin || exit 1
    dir=$BACKONTHREAD_DIR
    test ! -L "$dir" || exit 1
    test "$(git -C "$dir" rev-parse --show-toplevel)" = "$dir" || exit 1
    test "$(git -C "$dir" remote get-url origin)" = https://github.com/emoty88/backonthread.git || exit 1
    test "$(git -C "$dir" rev-parse --verify HEAD)" = "$BACKONTHREAD_COMMIT" || exit 1
    changes=$(git -C "$dir" status --porcelain --untracked-files=all --ignored) || exit 1
    test -z "$changes"
)
prepare_backonthread() (
    check_backonthread_pin || exit 1
    dir=$BACKONTHREAD_DIR
    umask 077
    mkdir "$dir" || exit 1
    git clone --no-checkout --depth 1 --branch v1.5.0 https://github.com/emoty88/backonthread.git "$dir" || exit 1
    test "$(git -C "$dir" rev-parse --verify HEAD)" = "$BACKONTHREAD_COMMIT" || exit 1
    git -C "$dir" checkout --quiet --detach "$BACKONTHREAD_COMMIT"
)
prepare_backonthread && verify_backonthread
```

On any failure stop before copying, registering, running or installing anything from the checkout. Use a physical path without symlink aliases. On later installs from the local marketplace, recheck the commit, origin and clean tree. Verify the installed skill against the reviewed source before use. Apply this process again for each update.

## Install with the Skills CLI

After source verification run `verify_backonthread && npx skills add "$BACKONTHREAD_DIR"` in your project. Select your client and project scope. If an older CLI lists multiple skills, select only `backonthread` with `--skill backonthread`. Skip this step if the plugin is already installed.

Ask “BackOnThread, help me set up this project.” To use the personal plugin instead, ask “BackOnThread, install the personal plugin for this client.” Follow the [scope guide](plugins/backonthread/skills/backonthread/references/install.md). Installing the skill alone does not register a marketplace or initialize project state.

The separate standalone CLI installer still provides its navigator and all 23 shortcuts. Install those together using [shared standalone workspaces](INSTALL.md#shared-standalone-workspaces).

## Install the published v1.5.0 through your agent

Open your project in Codex, Claude Code, Google Antigravity or GitHub Copilot and paste this message.

> Install BackOnThread v1.5.0 from https://github.com/emoty88/backonthread. Read INSTALL.md at tag v1.5.0, guide me through setup, then show me STATUS and ROADMAP.

Your agent handles installation. You choose the scope and approve the project files. No Python package or wheel is required.

**For the agent** — Verify the approved release commit before any install or update. If the project already has BackOnThread or Tasktrail state, [reconnect it](docs/agents.md#reconnect-existing-projects) without reinitializing it.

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

For a new installation use only the verified local checkout. Stop on any error.

```sh
verify_backonthread && codex plugin marketplace add "$BACKONTHREAD_DIR" &&
codex plugin add backonthread@backonthread-plugins &&
codex plugin list
```

### Personal plugin for Claude Code

```sh
claude plugin marketplace list
claude plugin list
```

For a new installation use the same verified local checkout. Stop on any error.

```sh
verify_backonthread && claude plugin marketplace add "$BACKONTHREAD_DIR" --scope user &&
claude plugin install backonthread@backonthread-plugins --scope user &&
claude plugin list
```

### Project-only skill for all four clients

Run `verify_backonthread` immediately before copying. Stop on failure.

Copy the entire `plugins/backonthread/skills/backonthread/` folder from the reviewed checkout to the appropriate **missing** destination inside the selected project.

| Client | Destination |
|---|---|
| Codex, Google Antigravity, GitHub Copilot CLI or VS Code Copilot | `.agents/skills/backonthread/` |
| Claude Code | `.claude/skills/backonthread/` |

When multiple clients share the same destination, install one copy and verify it in each client.

Refuse symlinked or conflicting destinations. Keep the references, templates, script, runtime directory and credits together. Never copy the entire checkout, a .git directory or any project state. Verify the copied inventory against the source. If personal installation is unavailable, offer this option and wait for approval before switching scope.

## 4. Start using it now

Confirm the personal plugin reports version 1.5.0 or the project skill matches the tagged source. If the version differs, explain the discrepancy before continuing. Locate the installed SKILL.md via the client installation result or the approved project path. Verify that the selected skill can render HELP without writing project data. If the client needs a reload, explain when it will discover the plugin. You can read the installed skill directly to continue setup in this conversation. Distinguish installation on disk from confirmed client discovery.

Follow [SKILL.md](plugins/backonthread/skills/backonthread/SKILL.md) and [interactive project setup](plugins/backonthread/skills/backonthread/references/setup.md). Ask the questions in chat, wait for the user's answers, and create only the approved files. End with a real STATUS and ROADMAP from the chosen project. Never replace this step with a list of commands for the user.

Standard mode preserves existing JSON projects. Review the [runtime guide](plugins/backonthread/skills/backonthread/references/runtime.md) before offering optional startup hooks or SQLite enrollment. Obtain approval for each change. Update all clients before migrating shared projects.

If no local tools or project access are available, explain the missing capability and give the installation message for a client with project access. Do not report success without verification.

For reconnecting or removing BackOnThread, see [agent setup](docs/agents.md).

## Shared standalone workspaces

This optional workflow is for a local checkout shared by clients on the same machine. The plugin instructions above continue to use project-local BackOnThread data. Do not mix stores for the same work. Existing plugin projects should use the plugin to recover their progress. Users of an explicit `collab v1 --database PATH` should keep using that path.

For a **new standalone registry**, use the verified checkout in its stable, private directory. Use Python 3.10 or newer on macOS or Linux. Review the generated links and client hooks before installation.

```sh
verify_backonthread && cd "$BACKONTHREAD_DIR" &&
./bin/collab install --init GUIDE --client codex --dry-run &&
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

Omit --client to detect local apps, or choose codex, claude, copilot, antigravity or all. Review workspace settings, enable the approved startup hooks and start a new chat. The installer links the 23 shortcuts and navigator into .agents/skills or .claude/skills, leaving unrelated entries in place. Keep generated hooks and symlinks out of shared commits. Doctor checks local files and SQLite integrity. Live discovery and permission to run hooks depend on the host.

Use collab-status to inspect current work and collab-resume to preview another stack. Save a checkpoint before switching clients. Explicitly hand off a held branch to an unassigned chat with collab-handoff, or release and claim available work. Always verify the destination branch, revision and next action. A transfer invalidates the previous writer. See [navigation](skills/collab-nav/references/navigation.md) and [view formats](components/collab-view/README.md).
