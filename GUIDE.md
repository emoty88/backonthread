# Your first project

Open your project in Codex, Claude Code, Google Antigravity or GitHub Copilot and [ask the agent to install BackOnThread](README.md#install-the-plugin-through-your-agent). Use the practice option if you want to try it without touching an existing project.

## Agree on a plan

**You** — Help me prepare a neighborhood walking guide. Start with one walk.

**Agent** — How will we know the first walk is ready?

**You** — A reviewer can follow it without help. Let's outline the route first.

**Agent** — I'll record the goal, add drafting and review milestones, and start a checklist with the outline. I'll keep the existing project instructions. May I create PROJECT.md, ROADMAP.md, stacks/main.md and private BackOnThread state in this folder?

After you approve, check **STATUS** for the first step and **ROADMAP** for the plan. Ask the agent to mark a milestone complete when you have evidence. A saved checkpoint records progress separately from the checklist.

## Interrupt, recover, return

1. “CHECKPOINT We chose the river path. Next, finish the directions.”
2. “CALL Check the crossing. Done when the weekend hours are confirmed. Read the park notice first.”
3. “CHECKPOINT Found the notice. Next, check its effective date.”
4. Open a new chat in the same project. Ask “BackOnThread, preview main. What did we need to check?” Expect the crossing task and the effective date.
5. If the old chat owns the stack, confirm the project and task before asking for a handoff. Then say “RETURN The crossing is open on weekends.”

**STACK** should now show the directions again. **HISTORY** keeps the crossing finding. A handoff changes who can write. Previewing the stack never does.

## Keep several efforts moving

Ask another chat to “Start a separate illustrations stack. Finish when each stop has a sketch. Begin at the bridge.” Use **STACK ALL** to compare writing and illustration progress. Agree which files each chat will edit.

If each walking guide has its own folder and milestones, ask BackOnThread to set up each as a project. Ask the agent to include the named subprojects in the parent project tree. Use **TREE** to inspect the hierarchy. BackOnThread only includes explicitly listed descendants.

## Keep evidence and reuse good work

Ask “Record the approved route-v1.md as an artifact.” Later, **ARTIFACTS** will show if its contents have changed. Ask “Register review-v1.md as version 1 of the route review checklist. Use it to verify distances before approval.” Another stack in this project can now find it in **COMPONENTS** and ask to use it. Save revisions at new file paths with distinct component IDs.

Read [the method](docs/method.md) for other ways to organize work.

## Stack lifecycle

Use **DONE** to finish the current task. Include the result, decisions, evidence and any remaining issues. A child returns you to its parent and gets a saved name such as `main@2`. Use **REOPEN main@2** to pick it up again. **RELEASE** leaves unfinished work available. **ARCHIVE** keeps inactive work out of normal navigation.

STACK, STACK ALL, TREE and REVIEW show unfinished work first. Use the counted filters to find completed or archived work. Filters change only the preview.
