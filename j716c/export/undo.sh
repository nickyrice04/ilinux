#!/bin/bash
# ./undo.sh [command|driver]    Puts back the exact earlier state. Safe to repeat. The driver part needs sudo, and a restart if it runs.
# If the camera driver is to be removed too, undo THIS one first: camera/undo.sh compares the module list with the day it was installed.
set -u; cd "$(dirname "$(readlink -f "$0")")"; . command/lib.sh; what=${1:-both}; bad=0
if [ $what != driver ]; then
  for p in "$A1|$B1" "$A2|$B2"; do a=${p%|*}; b=${p#*|}
    if [ ! -e "$b" ]; then :; elif cmp -s "$a" "$b"; then rm "$b"; else echo "kept: $b was changed since"; bad=1; fi; done
  [ -e "$B1" ] || [ -e "$B2" ] || echo "ok      eyelinux-hevc and the right-click entry are gone"
fi
if [ $what != command ]; then driver/undo.sh || bad=1; fi
exit $bad
