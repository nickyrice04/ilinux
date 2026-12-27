#!/bin/bash
# Same call, with the apps' fast-start hint (app group, as the real Chromium) and without it (background group). Order A B B A.
cd "$(dirname "$(readlink -f "$0")")"; L=../../lab.lock; n=0
one() { SLICE=$2 timeout -k 5 110 ./box.sh python3 -IB power.py results/hint-$1-${2%.slice}-$(echo $3 | tr : _).json $3 11 | grep -E "adds|FAILED"; }
export -f one
T=VP9:four-720:1500; F=AV1:four-1080:3000
for c in $T $F $T; do n=$((n+1)); flock -w 3500 $L bash -c "one $n app.slice $c; one $n background.slice $c"; n=$((n+1)); flock -w 3500 $L bash -c "one $n background.slice $c; one $n app.slice $c"; done
echo ALLDONE
