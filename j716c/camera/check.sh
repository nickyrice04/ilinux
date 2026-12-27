#!/bin/bash
# Is the fixed camera driver in force? Reads only; asks the camera for its sizes but never starts it.
# Exit 0: in force, or waiting for a restart. Exit 1: something needs a look.
set -u; cd "$(dirname "$(readlink -f "$0")")"; . ./lib.sh
is "$OLD" $OLD_SHA && echo "ok      original driver untouched" || { echo "CHECK   the original driver changed"; exit 1; }
[ -e "$NEW" ] || { echo "off     the fix is not installed"; exit 1; }
is "$NEW" $NEW_SHA || { echo "CHECK   $NEW is not our file"; exit 1; }
[ "$(chosen)" = "$(readlink -f "$NEW")" ] || { echo "CHECK   the next start would load $(chosen)"; exit 1; }
echo "ok      the next start loads the fixed driver"
[ -z "$TREE" ] || exit 0
case "$(loaded)" in
  $OLD_ID) echo "waiting for a restart: the original driver is still running"; exit 0;;
  $NEW_ID) echo "ok      the fixed driver is running";;
  "") echo "CHECK   no camera driver is running. Run ./undo.sh: it brings the original back without a restart."
      sudo -n dmesg 2>/dev/null | grep -iE 'apple.isp|coprocessor' | tail -5; exit 1;;
  *) echo "CHECK   an unknown camera driver is running"; exit 1;;
esac
sizes=$(timeout 10 tools/camstat info /dev/video0 | python3 -Ic 'import json,sys; d=json.load(sys.stdin); print(*sorted("%dx%d"%(s["width"],s["height"]) for s in d["sizes"]))')
want="1080x1080 1280x720 1280x960 1920x1080 640x480"
[ "$sizes" = "$want" ] && echo "ok      all five sizes on offer: $sizes" || { echo "CHECK   sizes on offer: ${sizes:-none}"; exit 1; }
