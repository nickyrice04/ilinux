#!/bin/bash
# Two extra passes: a loud talker close by, and a microphone volume left low. Does the call page move the system's microphone volume?
cd "$(dirname "$(readlink -f "$0")")"
flock -w 3400 ../../lab.lock timeout 235 bash -c './box.sh python3 -IB $PWD/run.py $PWD/work/runs/volume-loud call --talk=5; ./box.sh python3 -IB $PWD/run.py $PWD/work/runs/volume-low call --vol=0.5'
