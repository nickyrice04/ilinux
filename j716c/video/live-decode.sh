#!/bin/bash
# LIVE HARDWARE. Binds the video decoder driver (apple_avd) for under four minutes, tests it, and releases it.
# THIS CAN HANG THE MACHINE in the worst case: it starts a decoder that is off today. Save your work first.
# It did run once before on this kernel (H.264 only, December 12) without trouble. No window opens. Needs the charger, sudo and a quiet machine.
#   ./live-decode.sh --rehearse [--fast]   same test with a stand-in for the driver: no root, no device
#   ./live-decode.sh --run                 the real thing, once, no retry
# Puts back: the driver unbound, the firmware search path empty. Not put back until a restart: the kernel's note that the
# decoder's power switch has been claimed (it may then turn that switch off when idle; same as on December 12).
set -u; cd "$(dirname "$0")"
case "${1:-}" in --run) [ "$#" = 1 ] || exit 2; sudo -n true || { echo "needs sudo without a prompt"; exit 1; } ;; --rehearse) ;; *) sed -n 2,9p "$0"; exit 2 ;; esac
[ "$1" = --run ] && a= || a="$*"
exec 9>>../lab.lock; flock -w 280 9 || { echo "the lab lock is busy"; exit 1; }
# The time limit sends SIGINT first so that the test itself puts everything back.
timeout -s INT -k 20 232 systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 -p TasksMax=512 python3 -IB live_decode.py $a 9>&-
