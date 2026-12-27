#!/bin/bash
# ./apply.sh            both parts        ./apply.sh command | driver    one of them.      Safe to repeat.
#   command   eyelinux-hevc and a right-click entry in Files (Scripts, "Small HEVC copy"). Two files in the home folder. No root,
#             works at once.
#   driver    the encoder driver that keeps the chip at full clock. Needs sudo. RESTART: in force after the next normal restart.
set -eu; cd "$(dirname "$(readlink -f "$0")")"; . command/lib.sh; what=${1:-both}
case $what in both|command|driver) ;; *) sed -n 2,5p "$0"; exit 2;; esac
if [ $what != driver ]; then
  for p in "$A1|$B1" "$A2|$B2"; do a=${p%|*}; b=${p#*|}
    if [ -e "$b" ] || [ -L "$b" ]; then cmp -s "$a" "$b" || { echo "STOP: $b exists and is not this file" >&2; exit 1; }; fi; done
  for p in "$A1|$B1" "$A2|$B2"; do a=${p%|*}; b=${p#*|}; [ -e "$b" ] || install -Dm755 "$a" "$b"; done
  echo "installed: eyelinux-hevc and the right-click entry"
fi
if [ $what != command ]; then driver/apply.sh >/dev/null || exit 1; fi
exec ./check.sh $what
