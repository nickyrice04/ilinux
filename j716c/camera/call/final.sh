#!/bin/bash
# Final power set. The receiver does not decode. Per case: app group (as the owner's Chromium), half hint, no hint; then the order reversed.
cd "$(dirname "$(readlink -f "$0")")"; L=../../lab.lock; n=0
one() { case $2 in app) s=app.slice h=;; *) s=background.slice h=$2;; esac
  SLICE=$s HINT=$h timeout -k 5 80 ./box.sh python3 -IB power.py results/p-$1-$2-$(echo $3 | tr : _).json $3 8 | grep -E "adds|FAILED" | sed "s/^/$2 /"; }
export -f one
hold() { n=$((n+1)); flock -w 3500 $L bash -c 'n=$1; shift; while [ $# -gt 0 ]; do one $n $1 $2; shift 2; done' x $n "$@"; }
A=VP9:four-720:1500; B=AV1:four-1080:3000; C=H264:four-720:1500; D=VP9:four-1080:3000; E=H264:four-1080:3000
hold app $B 512 $B 0 $B; hold app $A 512 $A 0 $A; hold app $C app $D app $E
hold 0 $B 512 $B app $B; hold 0 $A 512 $A app $A; hold app $E app $D app $C
echo ALLDONE
