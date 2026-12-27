#!/bin/bash
# wheresave.sh LABEL LOAD...: small saves idle and during each load, with what they sleep on. Holds the lock per load.
cd "$(dirname "$0")"; l=$1; shift; mkdir -p scratch/out
[ "${LAB:-}" ] || { for x; do flock -w 3000 ../lab.lock env LAB=1 timeout -k 10 120 "$0" "$l" "$x"; done; exit; }
x=$1; trap 'systemctl --user stop loadlab-load.scope 2>/dev/null; find scratch/out -mindepth 1 -delete' EXIT
[ $x = none ] || { systemd-run --user --scope -q --collect --unit=loadlab-load --slice=loadapp.slice -p MemoryMax=90G -p MemorySwapMax=0 -p TasksMax=600 -- lab/loads.sh $x "$PWD/scratch" >/dev/null 2>&1 & sleep 4; }
systemd-run --user --scope -q --collect --slice=loadapp.slice -p MemoryMax=256M -- lab/where "$PWD/scratch" ${N:-150} ${BYTES:-4096} | sed "s/^{/{\"load\":\"$x\",/" >> runs/$l.jsonl
