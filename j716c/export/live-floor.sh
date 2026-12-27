#!/bin/bash
# For the coordinator, AFTER driver/apply.sh and a normal restart. About 3 minutes, holds the lab lock. Not dangerous:
# it encodes test pictures through the normal driver and flips that driver's own switch (soc_floor), which it puts back.
# Needs sudo for the switch and for reading the vote. No window opens. Use the Mac lightly meanwhile.
#   Expect: 1080p H.264 about 125 -> 275 frames/s, 4K HEVC about 35 -> 69, the whole export about 11.5 -> 6 s.
#   GAIN            keep the driver.
#   NO CLEAR GAIN   the Mac was busy (a busy processor raises the same clock) or the vote alone is not enough: run it once more
#                   when idle; if it repeats, driver/undo.sh and send me results/live-floor.json.
#   STOPPED         an error, a kernel message, or a vote not given back: driver/undo.sh, restart, send me the file.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
if [ -z "${STUB:-}" ]; then driver/check.sh || exit 1; fi
exec systemd-run --user --scope -q -p MemoryMax=3G -p MemorySwapMax=0 -p TasksMax=128 python3 -IB tools/floor_live.py
