#!/bin/bash
# Is it installed, unchanged and running, and what does it see? Changes nothing.
. "$(dirname "$(realpath "$0")")/common.sh"; bad=0
no() { echo "NO  $*"; bad=1; }
[ -e "$STATE/files" ] || { echo "not installed"; exit 1; }
while read -r _ f; do if [ ! -e "$f" ]; then no "missing: $f"; elif ! mine "$f"; then if [ "$f" = "$CONF" ]; then echo "note: you edited $f"; else no "changed since installation: $f"; fi; fi; done < "$STATE/files"
systemctl --user is-enabled --quiet $S || no "not enabled"
if systemctl --user is-active --quiet $S; then echo "running, $(systemctl --user show -P CPUUsageNSec $S | awk '{printf "%.0f ms", $1 / 1e6}') of processor time so far"; else no "not running: systemctl --user status $S"; fi
EYELINUX_LIGHT_ROOT=$T "$BIN" --show || no "the light sensor gives no reading, so the levels stay as they are"
[ $bad = 0 ] && echo OK; exit $bad
