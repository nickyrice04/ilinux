#!/bin/bash
# How fast does a resting group power down, what does waking it cost, and at what clock does it start? About 45 s, two cores.
cd "$(dirname "$(readlink -f "$0")")"; [ "${LAB:-}" ] || exec env LAB=1 flock -w 1500 ../../lab.lock timeout 200 "$0" "$@"
python3 -B ../../clock/quiet.py
for g in 1 3 5 10 20 50 100 200 500 2000 6000; do n=1500; [ $g -ge 500 ] && n=400; [ $g -ge 6000 ] && n=200
  ./hop 1 13 $g $n; ./hop 1 13 $g $n 14 spin; done
for g in 5 50 500; do ./hop 13 1 $g 800; ./hop 13 1 $g 800 2 spin; ./hop 13 7 $g 800; ./hop 13 7 $g 800 8 spin; ./hop 12 13 $g 800; done
for m in isb yield wfe; do for g in 50 500; do ./hop 1 13 $g 800 14 $m; done; done
