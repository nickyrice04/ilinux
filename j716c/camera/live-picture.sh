#!/bin/bash
# LIVE: turns the camera on six times for 6 s each. Run it AFTER live-first-use.sh, never before:
# it would use up the "never used since the start" state that script needs.
#
# Question: does telling the camera the mains frequency is 60 Hz, or holding 30 fps in dim light,
#           change flicker, noise and frame rate in this room? Best in the evening, with the lamps
#           the owner uses for calls. Someone sitting still in front of it is fine.
#
# Risk:     low. It uses two settings the driver offers to every program.
# Saves:    numbers only (results/picture-*.json). No picture is written anywhere.
# Restores: both settings, size and rate. The microphone is never opened. No window appears.
# Time:     about 50 s. Hard limit 200 s.
#
#   ./live-picture.sh --rehearse   stand-in camera, does not touch the real one
#   ./live-picture.sh --go         the real run
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
case "${1:-}" in --go|--rehearse) ;; *) sed -n '2,/^set -e/{/^set -e/!p}' "$0"; exit 2 ;; esac
mkdir -p scratch results
exec 9>>../lab.lock
flock -w 200 9 || { echo "The lab lock was busy for 200 s. Nothing was run." >&2; exit 75; }
exec timeout --foreground -k 10 200 \
  systemd-run --user --scope --quiet -p MemoryMax=3G -p MemorySwapMax=0 -p TasksMax=1024 -p RuntimeMaxSec=210 -- \
  python3 -IB tools/picture.py "$1"
