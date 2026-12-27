#!/bin/bash
# Offline checks on made-up files. Nothing here contacts the portal or the desktop.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
run() { taskset -c 3 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- "$@"; }
run python3 -IB test_portals.py
run patch --dry-run --batch -p1 -d reference/xdph-1.4.1 < candidate/window-restore-1.4.1.patch
run python3 -IB portal_ready.py --home /etc/skel --desktop Hyprland
