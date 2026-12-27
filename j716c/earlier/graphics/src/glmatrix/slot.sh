#!/bin/bash
# GPU slot plan for glmatrix and pace (coordinator msg_81bcb4d788e6: 09:08-09:18 EST, start below 60 C, stop at 75 C).
# Usage: src/glmatrix/slot.sh [START [DEADLINE]]  (defaults 09:08:05 and 09:17:30).
# Each step takes the shared lock through src/lab/guarded.py; exit 5 from a step (new GPU kernel line, guard,
# timeout) stops the whole plan; no step starts within 50 s of the deadline; notes/quiet.json blocks the rest.
# Order: the plain pacing workload first, the 37-scene feature probe (more unusual paths) after it, native last,
# so a safety stop late in the plan still leaves the earlier evidence. A step still running at the deadline gets
# SIGINT, then SIGKILL 10 s later (bwrap --die-with-parent takes the sandbox and Weston with it; the lock is flock).
set -u
cd "$(dirname "$0")/../.."
start=$(date -d "${1:-09:08:05}" +%s)
deadline=$(date -d "${2:-09:17:30}" +%s)
while [ "$(date +%s)" -lt "$start" ]; do sleep 5; done
step() {
  local left=$(( deadline - $(date +%s) ))
  if [ "$left" -le 50 ]; then echo "SKIP (deadline): $*"; return 0; fi
  echo "=== $(date +%H:%M:%S) $*"
  timeout --signal=INT -k 10 "$left" nice -n 10 "$@"
  local rc=$?
  if [ "$rc" -eq 5 ]; then echo "=== $(date +%H:%M:%S) STOP: safety condition in: $*"; exit 5; fi
  echo "--- rc=$rc"
  return 0
}
G=(python3 -I -B src/glmatrix/run.py)
P=(python3 -I -B src/pace/run.py)
step "${P[@]}" gpu sys zink wayland
step "${P[@]}" gpu sys native wayland
step "${P[@]}" gpu sys zink none
step "${P[@]}" gpu sys native none
step "${G[@]}" gpu sys zink
step "${G[@]}" gpu sys native
echo "=== $(date +%H:%M:%S) done"
