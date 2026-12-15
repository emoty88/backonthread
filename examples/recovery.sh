#!/bin/sh
set -eu
helper="$(cd "$(dirname "$0")/.." && pwd)/plugins/backonthread/skills/backonthread/scripts/backonthread.py"
run_example() { python3 -I -B "$helper" --session "$demo_session" "$@"; }
project=$(mktemp -d)
echo "Synthetic project in $project"
cd "$project"
demo_session=demo-one
run_example init 'Prepare release' 'Decision made' 'Decide whether to release'
run_example checkpoint 'Draft ready' 'Decide whether to release' -r 1
run_example call 'Investigate test' 'Mismatch identified' 'Read failure' -r 2
run_example checkpoint 'Expected 4' 'Compare actual value' -r 3
# This synthetic scenario includes approval to transfer control.
demo_session=demo-two
run_example resume
run_example handoff --confirm -r 4
run_example return 'Expected 4, got 5' -r 5
run_example resume
