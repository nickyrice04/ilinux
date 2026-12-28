#!/bin/bash
# DANGER: every step except check, show and accept can hang the Mac. Then its own timer resets it after two minutes and build 58 starts.
# Run by the coordinator, with the owner present, everything saved, nothing plugged in, in a guarded one-time start of eye1.
#   sudo ./live-sleep.sh check | devices | platform | timed | everyday | charger | video-devices | video | owner | lid | long | power | show | accept STEP
# One step per call, in this order. Results: results/BOOT/N-STEP.json. It never tries again by itself.
set -euo pipefail
here=$(dirname "$(readlink -f "$0")"); step=${1:-check}
case $step in
  check|show|accept) exec /usr/bin/python3 -I "$here/sleeptest.py" "$@";;
  devices|platform|timed|everyday|charger|video-devices|video|owner|lid|long|power) ;;
  *) sed -n 2,6p "$0"; exit 2;;
esac
[ $# = 1 ] || { echo "one step, nothing else" >&2; exit 2; }
[ "$(id -u)" = 0 ] || { echo "needs sudo" >&2; exit 2; }
case $step in long) most=8400;; power) most=2700;; lid) most=1200;; owner|everyday|charger|video) most=300;; *) most=180;; esac
# A system service of its own, so that a closed lid, which pauses apps and terminals, does not pause the test.
out=$here/results/last.txt; mkdir -p "$here/results"; : > "$out"
systemd-run --quiet --wait --collect --unit=eyelinux-sleep-test --property=RuntimeMaxSec=$most --property=MemoryMax=512M --property=MemorySwapMax=0 \
  --property=TasksMax=64 --property=LimitFSIZE=50M --property=StandardOutput="append:$out" --property=StandardError="append:$out" \
  /usr/bin/python3 -I "$here/sleeptest.py" "$step" && code=0 || code=$?
cat "$out"; [ -z "${SUDO_UID:-}" ] || chown -R "$SUDO_UID:$SUDO_GID" "$here/results"
exit $code
