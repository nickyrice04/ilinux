#!/bin/bash
# Is the faster encoder driver in force? Reads only, never starts the encoder.
# Exit 0: in force, or waiting for a restart. Exit 1: something needs a look.
set -u; cd "$(dirname "$(readlink -f "$0")")"; . ./lib.sh
is "$OLD" $OLD_SHA && echo "ok      original driver untouched" || { echo "CHECK   the original driver changed"; exit 1; }
[ -e "$NEW" ] || { echo "off     the faster driver is not installed"; exit 1; }
is "$NEW" $NEW_SHA || { echo "CHECK   $NEW is not our file"; exit 1; }
[ "$(chosen)" = "$(readlink -f "$NEW")" ] || { echo "CHECK   the next start would load $(chosen)"; exit 1; }
echo "ok      the next start loads the faster driver"
[ -z "$TREE" ] || exit 0
case "$(loaded)" in
  $OLD_ID) echo "waiting for a restart: the original driver is still running"; exit 0;;
  $NEW_ID) echo "ok      the faster driver is running";;
  "") echo "CHECK   no encoder driver is running. Run ./undo.sh, then restart."; sudo -n dmesg 2>/dev/null | grep -i 'apple.ave' | tail -5; exit 1;;
  *) echo "CHECK   an unknown encoder driver is running"; exit 1;;
esac
[ "$(cat /sys/module/apple_ave/parameters/soc_floor 2>/dev/null)" = Y ] && echo "ok      full clock while encoding is on" || { echo "CHECK   full clock while encoding is switched off"; exit 1; }
grep -qx apple-ave /sys/class/video4linux/*/name && echo "ok      the encoder is on offer" || { echo "CHECK   no encoder device"; exit 1; }
