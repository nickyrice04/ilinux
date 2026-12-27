#!/bin/bash
# hints_ab.sh 0110 : idle desktop, steady scrolling and pause-then-update, with no (0), full (1), half (2) or 35% (3) desktop hint.
cd /home/omarchy/Projects/eyelinux/summit/rollout/clock; [ "${LAB:-}" ] || exec env LAB=1 flock ../lab.lock "$PWD/hints_ab.sh" "$@"
trap './hint.sh 0; ./trial.sh off >/dev/null' EXIT; CLOCKD=v2/nohint/clockd ./trial.sh on >/dev/null
for c in $(echo $1 | grep -o .); do ./hint.sh $(case $c in 1) echo max;; 2) echo 50;; 3) echo 35;; *) echo 0;; esac); python3 -B quiet.py || echo NOT QUIET
  python3 -B desk.py hint-$c 10; (cd work; export PYTHONPATH=..; python3 -B ../energy.py scroll-$c timeout 50 ./nested.sh node smooth.mjs hint-$c scroll; timeout 50 ./nested.sh node smooth.mjs hint-$c taps); done
