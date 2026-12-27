#!/bin/bash
# The clock controller that knows kernels 79 and 100 and falls back to safe clocks on anything unfamiliar. For the coordinator; needs sudo through clock/apply.sh.
# On 58 it behaves as before. The one-time start of 100 works without it (the installed one runs there too, without the safe fallback).
#   switch.sh check | apply | undo
set -euo pipefail; here=$(dirname "$(readlink -f "$0")"); R=${CLOCK_DIR:-$(readlink -f "$here/../../clock")}; B=$here/before
OLD=e2d98395d57f1a64beeaaa3bcb8ccec69971f74bf5812da5533f27a9974f1f19; NEW=$(sha256sum < "$here/clockd.c" | cut -d' ' -f1); now=$(sha256sum < "$R/clockd.c" | cut -d' ' -f1)
case ${1:-check} in
  check) case $now in $OLD) echo "off     the controller made for 58 is in place";; $NEW) echo "ok      the controller that knows 58, 79 and 100 is in place";; *) echo "CHECK   clockd.c is neither of the two"; exit 1;; esac;;
  apply) [ "$now" = $OLD ] || { echo "clockd.c has changed since this was made, or it is already in place"; exit 1; }
    mkdir -p "$B"; cp -p "$R/clockd.c" "$R/test_clockd.py" "$R/clockd" "$B/"; cp "$here/clockd.c" "$here/test_clockd.py" "$R/"
    (cd "$R" && ./apply.sh) || { echo "putting the old one back"; "$0" undo; exit 1; };;
  undo) [ -e "$B/clockd.c" ] || { echo "nothing to undo"; exit 1; }; cp -p "$B/clockd.c" "$B/test_clockd.py" "$R/"; (cd "$R" && ./apply.sh) && rm -rf "$B";;
  *) sed -n 2,5p "$0"; exit 2;;
esac
