# BackOnThread work history

Run `./bin/collab v1 --database PATH --project KEY` followed by a command. Use a private local database outside the checkout. Supply the same path on every call. The first `init` creates the database and a main branch. Use a different stable identity per conversation. This CLI works independently of the [agent plugin](../../INSTALL.md).

## Workspace startup

For standalone recovery, configure a local command hook with `python3 -I "/path/to/hooks/v1_start.py" CLIENT "/path/to/work.db" KEY`. Use the absolute paths of this checkout and your private database. Use the [Antigravity](https://antigravity.google/docs/hooks/) named group with a direct `SessionStart` command for `antigravity`, or the [Copilot](https://docs.github.com/en/copilot/reference/hooks-reference) version 1 `sessionStart` Bash entry for `copilot`. Review the command before enabling it. Keep the configuration out of version control.

Startup supplies access metadata. Run `boot` with the same database and project for the saved task. Use the supplied `COLLAB_SESSION` prefix for each CLI call in that chat. Without a hook, set a unique per-chat `COLLAB_CHAT_ID` and clear inherited client IDs. The plugin’s `BACKONTHREAD_SESSION` belongs to its separate project store.

## Try the two-chat workflow

This disposable example runs in a subshell from the repository root. It assigns two synthetic identities only within that subshell. It does not alter client settings. Keep the printed directory private. Normal client commands use their native session environment.

```sh
(
set -eu
unset COLLAB_SESSION CODEX_THREAD_ID CLAUDE_SESSION_ID CLAUDE_CODE_SESSION_ID
demo=$(mktemp -d)
printf '%s\n' "$demo"
work() {
  local who="$1"
  shift
  COLLAB_CHAT_ID="$who" ./bin/collab v1 --database "$demo/work.db" --project PORTAL "$@"
}
field() { python3 -c 'import json,sys; print(json.load(sys.stdin)[sys.argv[1]])' "$1"; }
guard() { work "$1" status | field guard; }

work A init --root "$demo" --data '{"goal":"Build the portal","done":"Access verified","next":"Build the dashboard"}'
work A switch main
work A branch sessions --expected "$(guard A)"
work B switch sessions
work A commit -m "Dashboard ready" --data '{"step":"dashboard","next":"Test reporting"}' --expected "$(guard A)"
work B commit -m "Expiry verified" --data '{"decisions":{"expiry":"30 minutes"},"evidence":{"expiry":"Boundary test passed"}}' --expected "$(guard B)"
work A merge sessions > "$demo/review.json"
cat "$demo/review.json"
review=$(field review < "$demo/review.json")
work A merge sessions --apply "$review" --expected "$(guard A)"
work A status
work A graph --html > "$demo/graph.html"
work A verify
)
```

The example applies a known synthetic result. For real decisions, inspect the preview and its warnings before applying. Use the guard from the same status that informed your edits. Never automatically refresh it to force through a stale write. Pass `--operation <unique-id>` on mutations when a retry might be needed. Inspect `receipt <unique-id>` first after a timeout. Already processed requests return the original receipt.

## Start independent work

In an unassigned chat, say **NEW accessibility** or run `collab new accessibility`. The command creates and claims a root atomically. A name collision or an existing assignment leaves all stacks unchanged. For a different registered project, put `--project KEY` before `new`.

The bare command uses the name as a provisional goal. To save the task details immediately, run

```sh
collab new accessibility --data '{"goal":"Review keyboard access","done":"All controls reachable","next":"Check tab order"}'
collab status
```

From an assigned chat, use `branch NAME --orphan --data JSON` with your current guard to leave an independent stack available for someone else.

## Command reference

Global options precede the subcommand. Set `--project KEY` explicitly when working outside a registered root or creating a project. The deepest registered root wins otherwise. `./bin/collab v1 --help` lists the surface. Use `--help` on a verb for exact options.

| Task | Commands |
|---|---|
| Inspect | `projects --tree`, `branch --all`, `status`, `inspect NAME`, `show REF`, `log [REF]`, `diff LEFT [RIGHT]` |
| Navigate | `new NAME [--data JSON]`, `switch NAME`, `branch NAME [--from REF]`, `branch NAME --orphan --data JSON`, `switch -c NAME`, `switch -` |
| Save | `commit -m MESSAGE --data JSON`, `tag NAME [REF]`, `archive NAME` |
| Review | `merge NAME`, `merge --back`, `restore REF`, `revert REF`, `cherry-pick REF --fields decisions.expiry` |
| Coordinate | `handoff NAME --expected GUARD_FROM_INSPECT` from an unassigned chat, `release` from the holder |
| Visualize | `graph [--all] [--limit 50] [--before SEQ] [--html or --fragment]`, `roadmap`, `artifacts`, `components` |
| Inspect recovery | `legacy`, `boot`, `verify`, `export`, `receipt ID` |

Use `--expected GUARD` on active-branch writes. The first switch into available work needs no guard. `switch -c` reserves the parent, while `branch` creates an available branch and leaves the caller in place. A nested `switch -` releases the child and returns one level. A nested release saves the return chain. Reclaim the child to resume. A transfer moves the entire reserved chain and invalidates the previous writer.

**Snapshots.** Use strings for `goal`, `done`, `next`, `step`, `blocker`, `result`, `queue` and `return_to`. Use maps with stable item IDs for `decisions`, `steps`, `constraints`, `evidence`, `artifacts` and `outcomes`. Each supplied item replaces that item's value. JSON null removes it. Record artifacts as objects with a target, actual location and version when known. `status` checks the current existence of `actual_uri`. `show` returns the historical snapshot. `--data -` reads JSON from stdin. Never store credentials or transcripts.

**Review.** A reference is a branch, a tag or a unique commit prefix of at least six hex digits. Preview without `--apply`. If needed, pass `--resolve '{"decisions.expiry":"20 minutes"}'` and preview again. Preserve all proposal options including the message, selected fields, resolutions and next action when supplying `--apply REVIEW --expected GUARD`. Inspect the current status after writing. Full acceptance keeps two parents. Picking a subset records the source separately. Restore changes the recorded work context only. It cannot restore an external output. The CLI never invokes Git.

## Queues

Use `queue add migration --procedure registration-v1 --items '[{"name":"root","criteria":"Hooks verified"},{"name":"child","after":["root"],"criteria":"Child resolves"}]'` with the active guard. List prerequisites before their dependents. Append while the queue is a draft. Start freezes its contents.

1. `queue start migration --mode manual` starts a supervised run. `sequential` claims the next eligible item on successful completion. `parallel --capacity 2` allows two workers on direct child branches. Each worker must already have a session.
2. `queue next migration` returns an attempt ID, item ID and completion criteria. Perform the work in the client within its authorized scope. To attach a subqueue use `queue add ... --caller ITEM_ID`. Resolve it before finishing the caller.
3. `queue finish migration --attempt ID --evidence TEXT` records the verified result. `skip` and `fail` take a reason via the same evidence option. Failure pauses new claims. Existing attempts remain visible.
4. `queue list migration` shows the durable attempts. `queue pause migration` and `queue resume migration` control new claims. Verify prior effects before resuming an interrupted attempt. `queue retry migration --item NAME --reason TEXT` requeues a failed or skipped item after verification. Already completed items stay complete.

All queue writes require the owning branch guard. No background job runs external work, launches agents or merges worker results automatically.

## Local views and data safety

Use `graph` to inspect branches and commits without a server. The HTML export is a static page. Use the next cursor to regenerate earlier pages. Treat exports, previews and backups as private even when bindings are omitted.

- `--database NEW rehearse --source LEGACY_BACKUP` reads an explicit verified backup. This refers to older Collab SQLite databases only. The first registered key in each root becomes the project key and its stack maps to main. Validate that mapping before any promotion. Other stacks keep independent roots. `legacy` retains original records including parked work. Historical notes have unknown fields and separate recovery snapshots for the current paths.
- `--database CANDIDATE backup --to NEW` and `--database BACKUP restore-db --to NEW` refuse existing destinations. `restore REF` is a separate operation on work history.
- `--database CANDIDATE --project KEY export` emits project data without chat ownership or receipts. Local paths and project content remain private.

## Completion and recovery

CHECKPOINT records progress and keeps the reservation. RELEASE frees the held path. RETURN goes up one level. None completes the task. The legacy checkpoint flag `--lifecycle completed` still records a preference without releasing the holder. Use DONE for completion.

1. Read `status`. Pass the active guard and a fresh operation ID to `done -m "Verified the layout" --data - --expected GUARD --operation ID`. Example input for a verified task follows.

   ```json
   {"decisions":{"layout":"Keep the narrow layout"},"evidence":{"browser":"Passed at 360px"},"blocker":null,"next":"Recheck after a theme change"}
   ```

2. The message supplies the result unless the patch supplies one. Include outstanding issues in blocker. Existing decisions, evidence and artifacts carry forward. Open return paths, unfinished queues (including draft and paused) and running worker assignments block DONE. An independent fork has no return obligation.
3. Check `inspect NAME` for completed status, released ownership and the final tip. Check `status` for the immediate parent or an unassigned chat. A child records the old parent, revision and continuation before returning. Its results stay on the child. Use a reviewed merge to incorporate them separately.
4. To resume, read `status` and `inspect NAME`. Pass the target guard to `reopen NAME --expected TARGET_GUARD --operation ID`. When already on its parent, include `--parent-expected STATUS_GUARD`. An unassigned chat reserves the available parent path. A closed parent must be reopened first. Resolve other ownership or unrelated focus explicitly. A new return uses the parent's current continuation. Verify with `status` and `log NAME`. REOPEN includes the recovered snapshot and latest 50 history entries. Page older history with `log NAME --before SEQ`.

Main supports DONE and REOPEN. ARCHIVE retains its existing restrictions. From another held stack in the project use `archive NAME --expected GUARD --operation ID` for a released non-main branch without a return path or pending work. REOPEN also restores archived branches. Inspect and verify both operations. No records are deleted.

Each write uses one SQLite transaction and an operation receipt. After a timeout check `receipt ID` and current status. The optional `lifecycle_events` table is created on the first DONE, REOPEN or ARCHIVE and included in project exports. Reads need no migration. Imported snapshots and original commits remain immutable. A past RETURN that already cleared a return path cannot be reconstructed from fork ancestry alone.
