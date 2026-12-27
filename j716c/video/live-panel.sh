#!/bin/bash
# OPENS WINDOWS ON THE OWNER'S SCREEN for just under a minute. Only the coordinator starts this, and only when the owner agrees.
# It goes to an empty workspace, plays eight clips of 6.4 seconds in real mpv and Chromium windows, each saying what it is, then returns to
# the workspace and window that were in front. No sound. Chromium uses a throw-away profile, never the owner's.
# To stop it: switch to another workspace, or close the window. Needs: ./apply.sh done (all three parts), the charger, a quiet machine, no root.
#   ./live-panel.sh --rehearse    same thing on a private invisible screen, software on both sides
#   ./live-panel.sh --run         on the real screen, once
set -u; cd "$(dirname "$0")"
case "${1:-}" in --run | --rehearse) [ "$#" = 1 ] || exit 2 ;; *) sed -n 2,8p "$0"; exit 2 ;; esac
[ "$1" = --run ] && a= || a=$1
exec 9>>../lab.lock; flock -w "${WAIT:-60}" 9 || { echo "the lab lock is busy, nothing was opened"; exit 1; }
timeout -s INT -k 15 100 systemd-run --user --scope -q --slice=app.slice -p MemoryMax=5G -p MemorySwapMax=0 -p TasksMax=900 python3 -IB live_panel.py $a 9>&-
