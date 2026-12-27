#!/bin/bash
# hold.sh ARGS...: one busy.py run under the shared lock. The four-minute limit starts when the lock is ours.
cd "$(dirname "$0")"; exec flock -w 3000 ../lab.lock timeout -k 15 232 python3 -B busy.py "$@"
