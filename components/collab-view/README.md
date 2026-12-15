# collab-view v1.7

| Chat command | Presentation |
| --- | --- |
| `HELP` | Search the command guide by name or goal. Expand a command to see usage and effects. |
| `STACK` | Compact inspector with a stack selector, saved next action and checkpoint history |
| `STACK ALL` | Expandable project tree with the same details, ownership labels and a shortcut back to this chat |
| `TREE` | Connected project map with highlighted ancestors, project purpose and expandable stacks for each project |
| `ROADMAP` | Switch between the active stack checklist and project milestones |
| `HISTORY` | Browse checkpoints by stack, reverse revision order and expand saved actions or return points. Times use Pacific time. |
| `ARTIFACTS` | Filter recorded files by project or delivery status. Expand a row for its purpose, stack and version. Only metadata is included. |
| `COMPONENTS` | Filter the shared registry by type and origin. Expand a component for usage, location, dependencies and changes. |
| `STATUS` | Show the current task, stack checklist progress when available, saved next action and expandable checkpoint. |

The installed collab-nav skill routes explicit chat commands. Its internal STACK operation stays unchanged. Each invocation takes a fresh snapshot. Selecting a stack only changes the preview. An unassigned chat starts without a selection.

## Portable command

```sh
collab view status
collab view stack-all --format markdown
collab view history --format json
collab view roadmap --format html
```

All nine commands accept `auto`, `markdown`, `json` and `html`. Auto uses Markdown unless the caller advertises inline rendering with `COLLAB_INLINE_HTML=1`. An explicit format wins. Inline clients can request HTML directly. Output stays on stdout. Keep snapshots private. The HTML picker contains additional stacks for local preview. Text and JSON scope STACK and HISTORY to the current chat. Grouped HELP data lives in `help.json`.

## Reuse

From the system root, run a command and capture stdout as an inline HTML fragment for the visualization host.

```sh
python3 components/collab-view/render.py HELP
python3 components/collab-view/render.py STACK
python3 components/collab-view/render.py 'STACK ALL'
python3 components/collab-view/render.py TREE
python3 components/collab-view/render.py ROADMAP
python3 components/collab-view/render.py HISTORY
python3 components/collab-view/render.py ARTIFACTS
python3 components/collab-view/render.py COMPONENTS
python3 components/collab-view/render.py STATUS
```

Keep the renderer and the templates together under components/collab-view. It uses the sibling collab-nav implementation and its registry. Python callers can supply a different navigation script via `render(mode, nav_path)` using mode `compact` (STACK), `tree` (STACK ALL), `projects` (TREE), `roadmap` (ROADMAP), `history` (HISTORY), `artifacts` (ARTIFACTS), `components` (COMPONENTS), `status` (STATUS) or `help` (HELP). Registry order identifies the first stack for a shared root. Other stacks appear alongside that project's children. Project parent and category fields drive grouping.

The fragment includes checkpoint text for registered stacks. Keep snapshots private and outside Git. The component sends no network requests and writes no navigation records. Clients without inline rendering can present the same information in text.

## Lifecycle

Use Active, Completed, Archived or All on STACK, STACK ALL, TREE and REVIEW. Active includes paused and blocked work. GRAPH retains history. Keep HTML private because the embedded data includes other filters.
