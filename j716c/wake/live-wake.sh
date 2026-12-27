#!/bin/bash
# LIVE TEST: does a short wait before sleep, or not parking the clock, make this Mac faster at no cost in power?
#
# WHAT CAN HANG THE MACHINE: this loads lastwait.ko, whose code runs on every CPU each time it goes idle. A fault there stops
# the whole Mac, and only the power button helps. Save your work first. It passed 1,200 loads and unloads under load on this
# kernel in a virtual machine, but the virtual machine has other interrupt hardware. At loading it checks on every CPU that a
# masked interrupt is visible, and refuses to load otherwise.
# The other change, a 100 us latency limit on CPUs 0, 6 and 12 (this stops the clock driver from parking a resting group at
# 300 MHz), is an ordinary kernel setting.
#
#   ./live-wake.sh --go [speed] [keys] [rest] [call]    all four without a name. Each about 1.5 to 3.5 minutes, under the lab lock.
#   ./live-wake.sh --rehearse [...]                     same steps, short, against stand-ins: loads nothing, needs no root
#
# Every part: load, measure with settings alternating, unload. Undone on any exit, by a timer of its own after 4.5 minutes even
# if this script dies, and the module stops waiting by itself after 4 minutes. Stops at the first new kernel warning. No retry.
# Nobody at the keyboard for "rest" and "call", please. Results: runs/live-PART-TIME.json, and a table on the screen.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")"; HERE=$PWD; KO=$HERE/result/lastwait-live.ko; SUM=$HERE/result/lastwait-live.sha256; export FAKE=
case "${1:-}" in --go) SU="sudo -n" ;; --rehearse) export FAKE=$HERE/runs/fake; SU=$HERE/test/fake-sudo ;; *) sed -n '2,/^set -uo/{/^set -uo/!p}' "$0"; exit 2 ;; esac
shift; PARTS=("$@"); [ $# -gt 0 ] || PARTS=(speed keys rest call); for p in "${PARTS[@]}"; do case $p in speed|keys|rest|call) ;; *) echo "unknown part: $p"; exit 2 ;; esac; done
[ -z "$FAKE" ] || test/fake-setup
stop() { echo "STOP: $*" >&2; exit 1; }
[ "$(uname -r)" = 7.3.0-1-58-ARCH ] || stop "wrong kernel"
(cd result && sha256sum --status -c "$SUM") || stop "the module is not the tested one"
$SU true || stop "needs sudo without a password"
[ ! -d "$FAKE/sys/module/lastwait" ] || stop "lastwait is loaded already"
for c in 0 6 12; do [ "$(cat "$FAKE/sys/devices/system/cpu/cpu$c/power/pm_qos_resume_latency_us")" = 0 ] || stop "CPU $c already has a latency limit, somebody else set it"; done
# Firewall notices are warnings here too; the two lines about an unsigned outside module are expected.
export WARN='UFW BLOCK|lastwait: loading out-of-tree module|lastwait: module verification failed'
warnings() { $SU dmesg --level=emerg,alert,crit,err,warn | grep -vE "$WARN" | wc -l; }
AFTER=270; [ -n "$FAKE" ] && AFTER=${WATCH:-270}; STATE=$HERE/runs/state.$$; UNIT=lastwait-watchdog-$$; CHILD=
undo() { trap - EXIT; [ -n "$CHILD" ] && kill "$CHILD" 2>/dev/null; [ -s "$STATE" ] || return 0; $SU env FAKE="$FAKE" "$HERE/restore.sh" "$STATE" && { $SU systemctl stop $UNIT.timer 2>/dev/null; rm -f "$STATE"; }; }
trap undo EXIT; trap 'exit 130' INT TERM HUP
for part in "${PARTS[@]}"; do
  exec 9>>../lab.lock; flock -w 1500 9 || stop "the lab lock was busy"
  echo "== $part"; w0=$(warnings); for c in 0 6 12; do echo "$c $(cat "$FAKE/sys/devices/system/cpu/cpu$c/power/pm_qos_resume_latency_us")"; done > "$STATE"
  $SU systemd-run -q --collect --unit=$UNIT --on-active=$AFTER --timer-property=AccuracySec=1s env FAKE="$FAKE" "$HERE/restore.sh" "$STATE" || stop "no watchdog, so nothing was loaded"
  $SU insmod "$KO" for_s=240 || stop "the module did not load; see dmesg"
  WARN0=$w0 SU="$SU" timeout -k 5 232 python3 -B wake.py "$part" 9>&- & CHILD=$!; wait $CHILD; rc=$?; CHILD=
  $SU env FAKE="$FAKE" ./restore.sh "$STATE" || stop "could not restore; the watchdog tries again within $UNIT.timer"
  $SU systemctl stop $UNIT.timer 2>/dev/null; rm -f "$STATE"; w1=$(warnings); exec 9>&-
  [ "$w1" = "$w0" ] || { $SU dmesg --level=emerg,alert,crit,err,warn | grep -vE "$WARN" | tail -n $((w1 - w0)); stop "new kernel warnings"; }
  [ $rc = 0 ] || stop "$part ended with $rc"
done
echo "done, nothing left behind"
