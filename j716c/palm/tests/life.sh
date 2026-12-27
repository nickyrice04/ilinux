# Runs inside the test machine, from the palm folder. "restart" is played by unloading and loading the way udev does.
say() { echo "C == $*"; }; run() { "$@" 2>&1 | sed 's/^/C    /'; }
abs() { for i in /sys/class/input/input*; do [ "$(cat $i/name)" = "Apple MTP multi-touch" ] && echo $(( 0x$(cat $i/capabilities/abs) >> 55 & 1 )); done; }
again() { rmmod hid_magicmouse; udevadm control --exit; sleep 1; /usr/lib/systemd/systemd-udevd --daemon; udevadm trigger --action=add --subsystem-match=hid; udevadm settle -t 20; date -s '+1 hour' >/dev/null; }
F=/usr/local/lib/eyelinux-palm/$(uname -r)/hid-magicmouse.ko
say "before"; run ./check.sh
say "is the rule read by a udev that was already running?"; ./apply.sh >/dev/null 2>&1; rmmod hid_magicmouse; udevadm trigger --action=add --subsystem-match=hid; udevadm settle -t 20; echo "C    palm axis: $(abs)"; ./undo.sh >/dev/null 2>&1; rmmod hid_magicmouse; udevadm trigger --action=add --subsystem-match=hid; udevadm settle -t 20
say "apply on the running system"; run ./apply.sh; echo "C    palm axis now: $(abs)"
say "a device event right after apply must not reload anything"; udevadm trigger --action=add --subsystem-match=hid; udevadm settle -t 20; run ./check.sh
say "restart"; again; run ./check.sh
say "file damaged, restart: the original must step in"; mv $F /tmp/keep; echo broken > $F; again; echo "C    palm axis: $(abs)"; mv /tmp/keep $F; run ./check.sh
say "restart with the good file again"; again; run ./check.sh
say "undo while the new driver runs"; run ./undo.sh; run ./check.sh
say "restart"; again; echo "C    palm axis: $(abs)"; run ./undo.sh
say "no trackpad driver at all, then undo"; ./apply.sh >/dev/null 2>&1; rmmod hid_magicmouse; run ./check.sh; run ./undo.sh; echo "C    trackpad driver: $(basename $(readlink /sys/bus/hid/devices/0019:05AC:035A.0001/driver))"
say "left behind: $(ls /usr/local/lib/eyelinux-palm /etc/modprobe.d 2>&1 | tr '\n' ' ')"
