#!/bin/bash
# SECOND NEURAL ENGINE TEST. Run it only after live-first.sh said PASS since the last start of the laptop;
# it checks that. Three questions, each asked only if the one before was clean:
#  1. Do 20 more additions, each with new numbers, stay exact? Then 200 back to back, for the timing.
#  2. Can two different programs stay loaded and take turns (the second is a small image denoiser with 20
#     layers)? Does a loaded program survive the engine powering off?
#  3. Can one program replace another if we wait for the engine to power off in between? That is the way
#     around kernel report 7437, where a program loaded right after another one closed sometimes hung.
#
# This could hang the laptop too, but less likely than the first start. A failed load shows as a 3 second
# pause and STOPPED; the driver then restarts its engine by itself, up to five times a minute, and no restart
# of the laptop is needed unless the script says so. Frozen screen: hold the power button for ten seconds.
#
# --provoke adds 20 direct replacements without the wait, to see whether report 7437 affects this laptop.
# Expect that part to stop with a timeout. I do not recommend it: the answer would not change the design, the
# fix is already merged upstream, and it is the only step here that is likely to disturb the engine.
#
# Never retries, no root needed, about 40 seconds, at most four minutes.
#   ./live-repeat.sh --go [--provoke]
#   ./live-repeat.sh --rehearse clean [--provoke]
set -u
here=$(dirname "$(realpath "$0")")
run() {
  systemd-run --user --scope --quiet --collect -p MemoryMax=512M -p MemorySwapMax=0 -p TasksMax=32 -p RuntimeMaxSec=225 -- \
    bash -c 'ulimit -c 0 -f 8192; exec python3 -I -B -c "import sys; sys.path.insert(0, sys.argv.pop(1)); import live; sys.exit(live.main())" "$@"' _ "$here/live" "$@"
}
more=()
[ "${*: -1}" = --provoke ] && [ $# -gt 1 ] && more=(--provoke) && set -- "${@:1:$#-1}"
case "${1-}" in
  --go) [ $# = 1 ] || exit 2; exec 9<"$here/../lab.lock"; flock -w 600 9 || { echo "the lab lock stayed busy"; exit 2; }; run repeat "${more[@]}" ;;
  --rehearse) run repeat --rehearse "${2-}" "${more[@]}" ;;
  *) sed -n '2,/^set -u/{/^set -u/d;s/^# \{0,1\}//;p}' "$0"; exit 2 ;;
esac
