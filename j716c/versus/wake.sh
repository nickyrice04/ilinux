#!/bin/bash
# Is it sleep or clock speed? Reads and safe saves on one scratch file. About 50 s.
set -u; F=scratch.bin; trap 'rm -f $F; kill $(jobs -p) 2>/dev/null' EXIT
./storbench seqwrite $F -m 1024 -b 8192 >/dev/null
r() { local n=$1; shift; printf '%-46s' "$n"; "$@" | python3 -Ic 'import json,sys; d=json.loads(sys.stdin.readline()); print("%6.1f MB/s  middle %7.1f us  slowest 1%% %7.1f us"%(d["MB_per_s"],d["lat_us_p50"],d["lat_us_p99"]))'; }
spin() { taskset -c $1 timeout $2 sh -c 'while :; do :; done' & }
for t in "randread" "syncwrite"; do T="$t $F -b 4 -s 2"; for n in 1 2; do
r "$t: cpu 13" taskset -c 13 ./storbench $T
r "$t: cpu 13, asks for full clock" taskset -c 13 uclampset -m 1024 ./storbench $T
spin 14 2.4; r "$t: cpu 13, same group awake" taskset -c 13 ./storbench $T; wait
spin 1 2.4; r "$t: cpu 13, interrupt group awake" taskset -c 13 ./storbench $T; wait
r "$t: cpu 3, same group as the interrupt" taskset -c 3 ./storbench $T
done; done
