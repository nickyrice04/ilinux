#!/bin/bash
# yield.sh: which way should a build yield? Today, CPUs 0-11, and low weight + cap + short slices. Two one-minute runs each in alternated order, then one page run each.
# Each line is one hold of the lock, under four minutes. Balanced profile only.
cd "$(dirname "$0")"; B="compile --rounds 15 --warm 7 --order B"
./series.sh yield1 "$B" base,mid w20c50short,base mid,w20c50short
./series.sh yieldpage "compile --page --rounds 10 --warm 7 --order B" base,mid,w20c50short
