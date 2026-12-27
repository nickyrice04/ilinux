#!/bin/bash
cd /home/omarchy/Projects/eyelinux/summit/rollout/clock; [ "${LAB:-}" ] || exec env LAB=1 flock ../lab.lock "$PWD/rotate.sh" "$@"
trap './trial.sh off >/dev/null' EXIT; CLOCKD=v2/clockd ./trial.sh on >/dev/null; sleep 1; python3 -B rotate.py "$@"
