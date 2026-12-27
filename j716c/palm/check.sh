#!/bin/bash
# Is the trackpad driver with palm rejection in force? Reads only, never the finger data.
# Exit 0: in force, or waiting for a restart. Exit 1: something needs a look.
set -u; cd "$(dirname "$(readlink -f "$0")")"; . ./lib.sh
is "$OLD" $OLD_SHA && echo "ok      original driver untouched" || { echo "CHECK   the original driver changed"; exit 1; }
[ -e "$RULE" ] || [ -e "$NEW" ] || { echo "off     palm rejection is not installed"; exit 1; }
is "$NEW" $NEW_SHA && is "$RULE" $RULE_SHA && plan_new || { echo "CHECK   half installed or changed: run ./undo.sh, then ./apply.sh"; exit 1; }
echo "ok      the next start tries the new driver, then the original"
[ -z "$TREE" ] || exit 0
for d in /sys/bus/hid/devices/0019:*; do
  if grep -q "HID_NAME=Apple MTP keyboard" "$d/uevent"; then echo "ok      keyboard has its own driver: $(basename "$(readlink "$d/driver")")"; fi
done
case "$(loaded)" in
  $NEW_ID)
    abs=$(for i in /sys/class/input/input*; do if [ "$(cat "$i/name")" = "Apple MTP multi-touch" ]; then cat "$i/capabilities/abs"; fi; done)
    if [ -n "$abs" ] && (( 0x$abs >> 55 & 1 )); then echo "ok      the new driver is running and labels palms"
    else echo "CHECK   the new driver is running without its palm rule (axes: ${abs:-no trackpad})"; exit 1; fi;;
  $OLD_ID)
    if [ "$(stat -c %Z "$RULE")" -lt "$(awk '/^btime/{print $2}' /proc/stat)" ]; then
      echo "CHECK   the new driver did not load at the last start, the original stepped in:"
      sudo -n journalctl -b -q --no-pager 2>/dev/null | grep -iE "insmod|magicmouse" | head -5; exit 1
    fi
    echo "waiting for a restart: the original driver is still running";;
  "") echo "CHECK   no trackpad driver is running. Run ./undo.sh: it brings the original back without a restart."; exit 1;;
  *) echo "CHECK   an unknown trackpad driver is running"; exit 1;;
esac
