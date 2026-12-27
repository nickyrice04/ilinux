#!/bin/bash
# uclamp.sh rounds MIN... : the everyday tasks with a minimum utilization hint (0-1024), new controller, full ceiling.
set -eu; cd "$(dirname "$0")"
[ "${LAB:-}" ] || exec env LAB=1 flock ../lab.lock "$0" "$@"
trap './trial.sh off >/dev/null' EXIT; ./trial.sh on >/dev/null; n=$1; shift; sleep 1
for m in "$@"; do uclampset -m $m python3 -IB burst.py hint-$m $n; done
