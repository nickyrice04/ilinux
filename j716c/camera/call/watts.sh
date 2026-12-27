#!/bin/bash
# Full-length power runs across codecs, two per lock hold (about 160 s). Order reversed in the second round.
cd "$(dirname "$(readlink -f "$0")")"; L=../../lab.lock; n=0
hold() { n=$((n+1)); flock -w 3500 $L bash -c 'for c in "$@"; do timeout -k 5 110 ./box.sh python3 -IB power.py results/watts-'$n'-$(echo $c | tr : _).json $c 11 | grep -E "adds|sable|FAILED"; done' x "$@"; }
T=four-720:1500; F=four-1080:3000
hold VP9:$T H264:$T; hold AV1:$F VP8:$T; hold H264:$T VP9:$T; hold VP8:$T AV1:$F
echo ALLDONE
