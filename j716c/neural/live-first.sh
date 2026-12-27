#!/bin/bash
# FIRST START OF THE NEURAL ENGINE ON THIS LAPTOP. One question: does it start, add 128 numbers
# correctly, and switch itself off again?
#
# THIS STEP COULD HANG THE LAPTOP. It is unlikely: two other M5 Max models run newer versions of this driver, and an
# M5 ran this same kernel source and firmware. But nobody has started this engine on this model. Save open
# work first. Two different kinds of failure:
#  1. The likely one. The request times out after 3 to 60 seconds, the script says STOPPED, and the laptop
#     keeps working. If the engine then reads "quarantined", it stays off until the next restart. No hurry.
#  2. The unlikely one. The whole laptop freezes: picture still, pointer dead, no keyboard. This kernel does
#     not restart by itself after a crash. Hold the power button for about ten seconds, then start normally.
#     The driver writes nothing permanent, so a restart brings back exactly today's state.
#     results/first-*.json then still says "RUNNING", and its "doing" line names the step that froze it.
# If the script says STUCK, one process cannot be ended. Save work and restart; the desktop still works.
#
# The engine has its own power switch and memory translators. The camera driver uses functions from the
# engine's driver, but this kernel's device tree does not link the two, so a failed engine does not stop
# the camera. The script checks that link first and compares the camera's state afterwards.
#
# It never retries, sends nothing after the first surprise, needs no root (with passwordless sudo it also
# reads five counters), and takes about five seconds, at most two and a half minutes.
# It cannot put one thing back: the engine's stage reads "program" instead of "probe" until a restart.
# That is normal, and the engine is powered off either way.
#
#   ./live-first.sh --go                  the real run
#   ./live-first.sh --rehearse clean      same script on a made-up engine; any other word lists the scenarios
set -u
here=$(dirname "$(realpath "$0")")
run() {
  systemd-run --user --scope --quiet --collect -p MemoryMax=512M -p MemorySwapMax=0 -p TasksMax=32 -p RuntimeMaxSec=150 -- \
    bash -c 'ulimit -c 0 -f 8192; exec python3 -I -B -c "import sys; sys.path.insert(0, sys.argv.pop(1)); import live; sys.exit(live.main())" "$@"' _ "$here/live" "$@"
}
case "${1-}" in
  --go) [ $# = 1 ] || exit 2; timeout 20 sync; exec 9<"$here/../lab.lock"; flock -w 600 9 || { echo "the lab lock stayed busy"; exit 2; }; run first ;;
  --rehearse) run first --rehearse "${2-}" ;;
  *) sed -n '2,/^set -u/{/^set -u/d;s/^# \{0,1\}//;p}' "$0"; exit 2 ;;
esac
