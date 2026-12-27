#!/bin/bash
cd "$(dirname "$0")"; [ "${LAB:-}" ] || exec env LAB=1 flock ../lab.lock "$0" "$@"
trap './trial.sh off >/dev/null' EXIT; go() { python3 -B quiet.py || echo NOT QUIET; (cd work; python3 -IB taps.py "$@"); }
./trial.sh off >/dev/null; sleep 4; go installed; ./trial.sh on >/dev/null; sleep 1; go new; go new-hint512 uclampset -m 512; go new-hint1024 uclampset -m 1024; go new; ./trial.sh off >/dev/null; sleep 4; go installed
