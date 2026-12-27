#!/bin/bash
# Does memory layout, not clock speed, explain the two speeds of the one-thread benchmark? Full ceiling, one core.
cd /home/omarchy/Projects/eyelinux/summit/rollout/clock; [ "${LAB:-}" ] || exec env LAB=1 flock ../lab.lock "$PWD/layout.sh"
B=/home/omarchy/eyelinux/build/match/bin/cpubench; one(){ "$@" $B fma -t 1 -r 1 -s 0.4 2>/dev/null | python3 -c "import sys,json;print(round([json.loads(l) for l in sys.stdin if l.startswith('{')][-1]['aggregate_median'],1),end=' ')"; }
trap './trial.sh off >/dev/null' EXIT; CLOCKD=v2/clockd ./trial.sh on >/dev/null; python3 -B quiet.py
for k in "random:taskset -c 14" "fixed:taskset -c 14 setarch -R" "random-core15:taskset -c 15"; do echo "${k%%:*}"; for i in $(seq 14); do one ${k#*:}; done; echo; done
