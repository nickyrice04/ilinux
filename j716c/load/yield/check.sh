#!/bin/bash
# Is it installed, unchanged and running, and which build is giving way right now? Changes nothing.
. "$(dirname "$(realpath "$0")")/common.sh"; bad=0
no() { echo "NO  $*"; bad=1; }
[ -e "$STATE/files" ] || { echo "not installed"; exit 1; }
while read -r _ f; do if [ ! -e "$f" ]; then no "missing: $f"; elif ! mine "$f"; then case $f in *programs.txt) echo "note: you edited $f" ;; *) no "changed since installation: $f" ;; esac; fi; done < "$STATE/files"
systemctl --user is-enabled --quiet $S || no "not enabled"
if systemctl --user is-active --quiet $S; then echo "running, $(systemctl --user show -P MemoryCurrent $S | awk '{printf "%.1f MB", $1 / 1e6}'), $(systemctl --user show -P CPUUsageNSec $S | awk '{printf "%.0f ms", $1 / 1e6}') of processor time so far"; else no "not running: systemctl --user status $S"; fi
systemctl --user list-units 'yield-*.scope' --no-legend --plain | while read -r u _; do echo "giving way now: $u, $(systemctl --user show -P TasksCurrent "$u") threads"; done
[ $bad = 0 ] && echo OK; exit $bad
