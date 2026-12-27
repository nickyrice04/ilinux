#!/bin/bash
# Does waking cost more when the whole chip rests? A timer wakes CPU 13; who else is awake changes. Then the same question for 4 KiB reads. About 60 s.
cd "$(dirname "$(readlink -f "$0")")"; [ "${LAB:-}" ] || exec env LAB=1 flock -w 1500 ../../lab.lock timeout 200 "$0" "$@"
V=../../versus; F=../runs/scratch.bin; trap 'rm -f $F' EXIT; python3 -B ../../clock/quiet.py
bg() { systemd-run --user --scope -q --slice=background.slice -- "$@" & }
arm() { local k=$1; shift; [ "$k" = none ] || bg env KEEP=${KEEP:-slow} ./keep $T $k; sleep .15; "$@"; [ "$k" = none ] || wait; }
for g in 50 200 5000; do n=2500; T=1.2; [ $g = 5000 ] && n=200; for r in 1 2; do for k in none 14 7 1 "1 7 14"; do printf 'timer after %5s us, awake: %-7s ' $g "$k"; arm "$k" ./alarm 13 $g $n; done; done; done
./$V/storbench seqwrite $F -m 1024 -b 8192 >/dev/null; T=1.6
for r in 1 2; do for k in none 14 1 7 "1 14" "1 7 14"; do for K in slow fast; do [ "$k$K" = nonefast ] && continue; printf 'read 4 KiB on cpu 13, awake: %-7s keeper %s  ' "$k" $K
 KEEP=$K arm "$k" taskset -c 13 $V/storbench randread $F -b 4 -s 1 | python3 -Ic 'import json,sys; d=json.loads(sys.stdin.readline()); print("middle %5.1f us  slowest 1%% %5.1f us"%(d["lat_us_p50"],d["lat_us_p99"]))'; done; done; done
