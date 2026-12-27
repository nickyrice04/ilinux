#!/bin/bash
# LIVE TEST without the module: only the 100 us latency limit on CPUs 0, 6 and 12, so a resting group keeps its clock.
# An ordinary kernel setting, nothing is loaded. Undone on any exit, by a timer of its own after 5 minutes if this script dies, and by a restart.
#   ./live-nopark.sh [speed] [keys] [rest] [call]
set -uo pipefail; cd "$(dirname "$(readlink -f "$0")")"; HERE=$PWD; export FAKE= NOMOD=1 SU="sudo -n" WARN='UFW BLOCK'
PARTS=("$@"); [ $# -gt 0 ] || PARTS=(speed); for p in "${PARTS[@]}"; do case $p in speed|keys|rest|call) ;; *) echo "unknown part: $p"; exit 2;; esac; done
stop() { echo "STOP: $*" >&2; exit 1; }
[ ! -d /sys/module/lastwait ] || stop "the module is loaded"
for c in 0 6 12; do [ "$(cat /sys/devices/system/cpu/cpu$c/power/pm_qos_resume_latency_us)" = 0 ] || stop "CPU $c already has a limit"; done
mkdir -p runs/nomod; for f in max_us scope refill_ms bank_ms dry; do echo 0 > runs/nomod/$f; done; echo "waited_us 0" > runs/nomod/stats
W=(sh -c 'for c in 0 6 12; do echo 0 > /sys/devices/system/cpu/cpu$c/power/pm_qos_resume_latency_us; done'); U=nopark-watchdog-$$; K=
trap 'trap - EXIT; [ -z "$K" ] || kill $K 2>/dev/null; sudo -n "${W[@]}"; sudo -n systemctl stop $U.timer 2>/dev/null' EXIT; trap 'exit 130' INT TERM HUP
for part in "${PARTS[@]}"; do
  exec 9>>../lab.lock; flock -w 600 9 || stop "the lab lock was busy"; echo "== $part"
  sudo -n systemd-run -q --collect --unit=$U --on-active=300 --timer-property=AccuracySec=1s "${W[@]}" || stop "no watchdog"
  WARN0=$(sudo -n dmesg --level=emerg,alert,crit,err,warn | grep -vcE "$WARN") timeout -k 5 240 python3 -B wake.py "$part" 9>&- & K=$!; wait $K; rc=$?; K=
  sudo -n "${W[@]}"; sudo -n systemctl stop $U.timer; exec 9>&-; [ $rc = 0 ] || stop "$part ended with $rc"
done
echo "limits now: $(cat /sys/devices/system/cpu/cpu{0,6,12}/power/pm_qos_resume_latency_us | xargs)"
