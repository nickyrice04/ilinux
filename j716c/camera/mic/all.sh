#!/bin/bash
# Every pass of the synthetic room, 100 s each, the lab lock taken anew for each so other jobs can run in between.
cd "$(dirname "$(readlink -f "$0")")"; L=$PWD/../../lab.lock
while read -r name args; do
  [ -s work/runs/$name/run.json ] && grep -q pipewire_cores work/runs/$name/run.json && continue
  flock -w 3000 "$L" timeout 140 ./box.sh python3 -IB $PWD/run.py $PWD/work/runs/$name $args || echo "$name failed"
done <<'X'
plain plain
call call
off off
call-otherapp call --other
clean clean
call-loud call --echo=10
clean-loud clean --echo=10
plain-loud plain --echo=10
call-2 call
clean-2 clean
X
