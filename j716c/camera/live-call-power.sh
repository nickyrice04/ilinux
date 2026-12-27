#!/bin/bash
# LIVE, harmless: what does sending video in a call cost the whole laptop, encoded in software as today?
# A recorded clip plays the camera. No camera, no microphone, no network, no window, nothing installed or changed.
# It only reads the power sensor (the one battery/meters.py checked against the battery).
#
#   ./live-call-power.sh --go           typical call: VP9 at 1280x720, 1.5 Mbit/s     about 75 s, limit 110 s
#   ./live-call-power.sh --go worst     heaviest here: AV1 at 1920x1080, 3 Mbit/s     about 75 s, limit 110 s
#   ./live-call-power.sh --rehearse     the same in 35 s; numbers too short to use
#
# Useful for comparing power modes, or before and after a change to the clock controller's fast-start hint.
# Screen as usual, nobody touching the machine, other workers quiet. The receiving side does not decode.
# Expect on AC, Balanced: typical about 1.6 W, worst about 7 W. Without the hint: about 0.6 W and 3 W (Power Saver
# should land there, not tested). It says "NOT usable" by itself if something else ran or the charger or screen changed.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
case "${1:-}" in --go) S=11 ;; --rehearse) S=2 ;; *) sed -n '2,/^set -e/{/^set -e/!p}' "$0"; exit 2 ;; esac
case "${2:-typical}" in typical) C=VP9:four-720:1500 ;; worst) C=AV1:four-1080:3000 ;; *) echo "typical or worst" >&2; exit 2 ;; esac
mkdir -p results
exec 9>>../lab.lock
flock -w 280 9 || { echo "The lab lock was busy. Nothing was run." >&2; exit 75; }
timeout --foreground -k 10 110 call/box.sh python3 -IB call/power.py "results/$([ "$1" = --go ] || echo rehearsal-)call-power-${2:-typical}-$(date +%Y%m%dT%H%M%S).json" "$C" "$S" 9>&-
