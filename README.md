<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="plugins/backonthread/assets/icon-dark.png">
  <img src="plugins/backonthread/assets/icon.png" width="112" height="112" alt="BackOnThread">
</picture>

# BackOnThread

**Work with AI the way you think.**

Your thinking isn't linear. Most AI conversations are.

One question leads to another. By the time you find an answer, the decision that started it all is buried in the chat.

BackOnThread lets you save what you decided and why, follow a side question, then bring what you learned back to the task you paused. Open the same project folder in a new chat or another supported AI agent to see where you stopped and what comes next.

*Never lose the thread.*

**Codex · Claude Code · GitHub Copilot · Google Antigravity**

[Get started](README.md#install-the-plugin-through-your-agent) · [Try the demo](README.md#try-the-demo) · [Token usage](README.md#startup-token-usage) · [Setup options](README.md#supported-agents)

</div>

![A checkout test uncovers a duplicate charge. A fresh chat recovers the next fix, then returns to order confirmation.](docs/checkout/demo.gif)

## Why BackOnThread?

| When you open a fresh chat… | BackOnThread can show you… |
| --- | --- |
| “What were we doing?” | The task and your last saved finding. |
| “What should I try next?” | The next step you recorded. |
| “What did I interrupt?” | The exact step to return to after the fix. |

## Start with one skill

Follow the [verified installation guide](INSTALL.md#verify-the-release-before-installation) to check the release commit, then install the local copy with the Skills CLI.

Ask **“BackOnThread, help me set up this project.”** The skill includes the tracking tools. Codex and Claude Code users can also ask for a personal plugin across projects. [Setup options](INSTALL.md#install-with-the-skills-cli)

## Install the plugin through your agent

Open your project and paste this into your chat.

```text
Help me install BackOnThread from https://github.com/emoty88/backonthread
and set up a practice project.
```

[Installation guide](INSTALL.md)

## Try the demo

You're testing checkout when a customer gets charged twice. Open each message to see what the agent can recover. No installation needed.

<details>
<summary><strong>1 · Codex</strong> — “Let’s pause checkout and figure out why the payment went through twice.”</summary>

The agent saves your place in checkout and opens a side task. After reproducing the bug, you tell it what to remember.

> The retry sent a second charge. Please save that. Next time, let's try reusing the same payment key.

![The checkout task and payment investigation together](docs/checkout/stack.png)

</details>

<details>
<summary><strong>2 · Claude Code</strong> — “Where did we leave off with checkout?”</summary>

Open the same local project with BackOnThread installed in both agents. A fresh chat can preview the saved work.

> We paused order confirmation to investigate a duplicate charge. The retry sent a second payment. Next, try reusing the payment key.

![A fresh chat showing the saved finding and proposed fix](docs/checkout/status.png)

If the previous chat still owns the task, confirm the project and task before transferring control.

> That's the right task. Please hand it over to this chat so we can continue here.

</details>

<details>
<summary><strong>3 · After the fix</strong> — “I verified we only charge once now. Let’s get back to checkout.”</summary>

The agent records the result and brings you back to testing order confirmation.

![The saved fix and return to order confirmation](docs/checkout/history.png)

</details>

```text
Test order confirmation
  ├─ Investigate the duplicate charge
  │  Confirm the fix with a retry
  ↩ Resume the order confirmation test
```

## Startup token usage

In a synthetic test of the **standalone CLI**, the startup summary grew by **3 estimated tokens** as saved history grew from 28 to 10,000 commits.

| Saved commits | Summary tokens | Median startup |
| ---: | ---: | ---: |
| 28 | 64 | 58 ms |
| 1,000 | 66 | 66 ms |
| 10,000 | 67 | 61 ms |

<details>
<summary>How we measured it</summary>

The [benchmark](tests/v1/benchmark.py) repeats the same task data to isolate the effect of history length. The read-only boot command retrieves a compact summary for the assigned chat. We timed 15 runs after the first and estimated the summary size with `o200k_base`.

These figures cover only the standalone startup summary. Task wording, hardware, and tokenizers vary. Total chat usage also includes instructions, tools, and conversation. Timings exclude network and model latency.

</details>

## What else can I ask?

| Ask in your own words | What you'll see |
| --- | --- |
| “How did we get here?” | The path from the original task to this one. |
| “What's left before we ship?” | [The checkout checklist](docs/checkout/roadmap.png) and project milestones. |
| “What changed since yesterday?” | Saved decisions, findings, and completed tasks. |
| “Which files did we deliver?” | Recorded files and whether they've changed or gone missing. |

Use **DONE** to finish the current task. Include the result, decisions, evidence and any remaining issues. A child returns you to its parent and gets a saved name such as `main@2`. Use **REOPEN main@2** to pick it up again. **RELEASE** leaves unfinished work available. **ARCHIVE** keeps inactive work out of normal navigation.

STACK, STACK ALL, TREE and REVIEW show unfinished work first. Use the counted filters to find completed or archived work. Filters change only the preview.

[Explore all ten views](VIEWS.md) · [Walk through your first project](GUIDE.md)

## Supported agents

Use the project skill to share work across agents in the same local folder. Codex and Claude Code also offer personal plugins.

<details>
<summary>Compare installation options</summary>

| Agent | Personal plugin | Project skill | Standalone CLI |
| --- | :---: | :---: | :---: |
| Codex | Yes | Yes | Yes |
| Claude Code | Yes | Yes | Yes |
| GitHub Copilot | — | Yes | Yes |
| Google Antigravity | — | Yes | Yes |

For parallel work, the [standalone CLI](INSTALL.md#shared-standalone-workspaces) adds branching, merging, and 23 shortcuts. **It uses a separate SQLite database.** Plugin history doesn't sync to it.

</details>

Menus and inline views vary by client. Copilot and Antigravity recovery tests used simulated sessions.

## What stays local

The plugin saves progress in `.backonthread/` by default. Keep it out of Git and back it up privately. Startup hooks can help the agent recover your task without a background service. Ask to check another project by path or [enroll it for name lookup](plugins/backonthread/skills/backonthread/references/runtime.md). Your agent's own data handling still applies.

[Privacy](SECURITY.md) · [Documentation](docs/method.md) · [Release notes](CHANGELOG.md) · [Contribute](CONTRIBUTING.md) · [MIT license](LICENSE)

[Privacy](PRIVACY.md) · [Support](SUPPORT.md)
