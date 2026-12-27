#!/bin/bash
# Changes nothing. Run it after the login that follows apply.sh.
source "$(dirname "$(readlink -f "$0")")/common.sh"; v=$(version); echo "uwsm $v"
[[ $v == 0.27.1-1.1 ]] || { echo "the trial package is not installed (a system update replaces it)"; exit 0; }
query -Qkk uwsm 2>/dev/null | tail -n 1
journalctl --user -b -q -o short-unix -u wayland-wm-app-daemon.service | awk '/Started Fast/ && !a {a=$1} /received:/ && !b {b=$1} END {printf "first app request %.0f ms after the launcher service started. Expect under 200, it was 1006\n", (b - a) * 1000}'
