#!/bin/bash
# LIVE: turns the camera on for about 15 s in total. Run once, after apply.sh and a restart,
# before anything else has used the camera.
#
# Question: does the very first camera use after a start now work for an app that insists on 1280x720?
#           Before the fix this page got "OverconstrainedError".
# Expect:   five sizes before first use, the page opens, then 720p and 1080p at 30 fps with nothing lost.
#           Anything else: note the message, run ./undo.sh, restart.
#
# Risk:     low. The new code only fills in the size list. New here: the first stream since the start is
#           720p instead of 1080p. If the camera's processor hung, the camera would stay off until a
#           restart; the rest of the machine should not be affected.
# Saves:    numbers only (results/after-fix-*.json). No picture is written. The microphone is never opened.
# Time:     about 30 s. Hard limit 90 s.
#
#   ./live-after-fix.sh --rehearse   stand-in camera, does not touch the real one
#   ./live-after-fix.sh --go         the real run
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
case "${1:-}" in --go|--rehearse) ;; *) sed -n '2,/^set -e/{/^set -e/!p}' "$0"; exit 2 ;; esac
mkdir -p scratch results
[ "$1" = --rehearse ] && rm -f rehearsal/used rehearsal/used.settings
exec 9>>../lab.lock
flock -w 200 9 || { echo "The lab lock was busy for 200 s. Nothing was run." >&2; exit 75; }
exec timeout --foreground -k 10 90 \
  systemd-run --user --scope --quiet -p MemoryMax=3G -p MemorySwapMax=0 -p TasksMax=1024 -p RuntimeMaxSec=100 -- \
  python3 -IB tools/after_fix.py "$1"
