#!/bin/bash
# LIVE: turns the camera on for about 45 s in total. Run once, right after a start and
# before anything else has used the camera (that state is gone after this run).
#
# Question: which sizes does the camera offer before and after its first use, does a strict
#           1280x720 page fail and then work, how steady is 1080p30 and what does it cost?
#
# Risk:     low. This exact kernel started this camera cleanly on December 11. The camera's
#           own processor boots here for the first time since the restart. If it hung, the camera would stay
#           unusable until a restart; the rest of the machine should not be affected.
# Saves:    numbers only (results/first-use-*.json). No picture is written anywhere.
# Restores: size and rate. The microphone is never opened. No window appears.
# Time:     about 100 s. Hard limit 200 s.
#
#   ./live-first-use.sh --rehearse   stand-in camera, does not touch the real one
#   ./live-first-use.sh --go         the real run
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
case "${1:-}" in --go|--rehearse) ;; *) sed -n '2,/^set -e/{/^set -e/!p}' "$0"; exit 2 ;; esac
mkdir -p scratch results
[ "$1" = --rehearse ] && rm -f rehearsal/used rehearsal/used.settings
exec 9>>../lab.lock
flock -w 200 9 || { echo "The lab lock was busy for 200 s. Nothing was run." >&2; exit 75; }
exec timeout --foreground -k 10 200 \
  systemd-run --user --scope --quiet -p MemoryMax=3G -p MemorySwapMax=0 -p TasksMax=1024 -p RuntimeMaxSec=210 -- \
  python3 -IB tools/first_use.py "$1"
