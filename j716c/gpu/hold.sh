#!/bin/bash
# hold.sh LABEL ARGS...: one hold of the shared lock for busygpu.py, at most 235 s
cd "$(dirname "$0")"; exec flock -w 3000 ../lab.lock timeout -k 30 235 python3 -B busygpu.py "$@"
