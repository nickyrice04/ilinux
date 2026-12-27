#!/bin/bash
# Puts everything live-wake.sh changes back: waiting off, module out, the three latency limits as they were. Safe to run twice.
# Called by live-wake.sh on every exit and, on its own, by the watchdog timer. FAKE=dir makes it act on stand-ins (rehearsal).
set -u; F=${FAKE:-}; P=$F/sys/module/lastwait; Q=$F/sys/devices/system/cpu; S=${1:?state file}; r=0
[ -e "$P/parameters/max_us" ] && echo 0 > "$P/parameters/max_us"
if [ -s "$S" ]; then while read -r c v; do [ "$(cat "$Q/cpu$c/power/pm_qos_resume_latency_us")" = "$v" ] || echo "$v" > "$Q/cpu$c/power/pm_qos_resume_latency_us" || r=1; done < "$S"; fi
if [ -d "$P" ]; then if [ -n "$F" ]; then rm -r "$P"; else rmmod lastwait || r=1; fi; fi
[ -d "$P" ] && r=1; [ $r = 0 ] && echo "restored: module out, limits back" || echo "NOT RESTORED: check lsmod and pm_qos_resume_latency_us of CPUs 0, 6, 12"; exit $r
