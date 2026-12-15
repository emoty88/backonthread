<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/icon-dark.png">
  <img src="assets/icon.png" width="112" height="112" alt="BackOnThread">
</picture>

# BackOnThread

**Work with AI the way you think.**

Your thinking isn't linear. Most AI conversations are.

One question leads to another. By the time you find an answer, the decision that started it all is buried in the chat.

BackOnThread lets you save what you decided and why, follow a side question, then bring what you learned back to the task you paused. Open the same project folder in a new chat or another supported AI agent to see where you stopped and what comes next.

*Never lose the thread.*

## Install in Claude Code

In Claude Code 2.1.275 or later, run

```text
/plugin install backonthread --marketplace emoty88/backonthread
```

For Codex or older Claude Code versions, follow the [installation guide](https://github.com/emoty88/backonthread/blob/main/INSTALL.md).

## Try it in two chats

Open a project in Claude Code or Codex with the plugin enabled. Use the same project folder in both chats.

1. Ask **“BackOnThread, help me set up this project.”** Choose a goal and review the proposed files before approving setup.
2. As you work, say **“Save this decision. We chose Saturday so families can attend. Next, draft the workshop invitation.”**
3. In a fresh chat, ask **“BackOnThread, where did we stop?”** You can preview the saved work without taking ownership. Request a handoff when you want the new chat to continue it.

## Requirements and storage

Use macOS or Linux with Git and Python 3.10 or newer, including SQLite support. The plugin bundles its Python helper. Standard mode saves progress locally in `.backonthread/` and starts no background service. Keep that folder out of version control. Each project has its own history.

See the [project repository](https://github.com/emoty88/backonthread) for examples.

[Privacy](skills/backonthread/references/PRIVACY.md) · [Support](skills/backonthread/references/SUPPORT.md)
