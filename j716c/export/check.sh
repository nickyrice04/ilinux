#!/bin/bash
# Reads only. Exit 0: everything asked for is in place or waits for a restart.   ./check.sh [command|driver]
cd "$(dirname "$(readlink -f "$0")")"; . command/lib.sh; what=${1:-both}; bad=0
if [ $what != driver ]; then
  if cmp -s "$A1" "$B1" && cmp -s "$A2" "$B2" && [ -x "$B1" ] && [ -x "$B2" ]; then echo "ok      eyelinux-hevc and the right-click entry are in place"
  else echo "CHECK   eyelinux-hevc or its right-click entry is missing or changed"; bad=1; fi
fi
if [ $what != command ]; then driver/check.sh || bad=1; fi
exit $bad
