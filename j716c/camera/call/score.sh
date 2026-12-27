#!/bin/bash
cd "$(dirname "$(readlink -f "$0")")"; L=../../lab.lock
for c in four johnny; do flock -w 3500 $L timeout -k 5 236 systemd-run --user --scope -q -p MemoryMax=4G -p CPUQuota=300% nice python3 -IB quality.py results/quality-$c.json {VP8,VP9,AV1,H264}:$c-720:1500 {VP8,VP9,AV1,H264}:$c-1080:3000; echo "rc=$?"; done
