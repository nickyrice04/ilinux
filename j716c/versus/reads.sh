#!/bin/bash
# Why are small random reads slower than in macOS (58 us)? Reads only. About 40 s.
set -u; F=scratch.bin; D=/dev/nvme0n1; trap 'rm -f $F; kill $(jobs -p) 2>/dev/null' EXIT
./storbench seqwrite $F -m 1024 -b 8192 >/dev/null
r() { local n=$1; shift; printf '%-44s' "$n"; "$@" | python3 -Ic 'import json,sys; d=json.loads(sys.stdin.readline()); print("%6.1f MB/s  middle %5.1f us  slowest 1%% %5.1f us"%(d["MB_per_s"],d["lat_us_p50"],d["lat_us_p99"]))'; }
R="randread $F -b 4 -s 2"
for n in 1 2; do
r "file, as is" ./storbench $R
r "file, on a fast core (cpu 13)" taskset -c 13 ./storbench $R
r "file, on cpu 3" taskset -c 3 ./storbench $R
taskset -c 14 timeout 2.6 sh -c 'while :; do :; done' & r "file, cpu 13, neighbour awake" taskset -c 13 ./storbench $R; wait
done
sudo -n true 2>/dev/null && for n in 1 2; do r "whole drive, no filesystem, cpu 13" sudo -n taskset -c 13 ./rawread $D; done
grep -i nvme /proc/interrupts | awk '{m=0; for(i=2;i<=19;i++) if($i>m){m=$i;c=i-2}; print "interrupts mostly on cpu",c,"("m") ",$NF}' | sort | uniq -c | head
