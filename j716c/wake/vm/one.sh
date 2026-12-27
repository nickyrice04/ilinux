#!/bin/bash
# one.sh NAME KIND MODULE [args]: one run under the lab lock, six cores at most, under four minutes.
cd "$(dirname "$(readlink -f "$0")")"; exec flock -w 3000 ../../lab.lock timeout -k 5 238 systemd-run --user --scope -q --slice=background.slice -p MemoryMax=5G -p MemorySwapMax=0 -p CPUQuota=800% -p TasksMax=128 nice -n 10 python3 -I run.py "$@"
