#!/bin/bash
# yield3.sh: today against the finished service (yield/yieldd), which finds and moves the build by itself. Three one-minute runs each in alternated order, then two page runs each.
cd "$(dirname "$0")"; B="compile --rounds 15 --warm 7 --order B"
./series.sh yield3 "$B" base,svc svc,base base,svc
./series.sh yieldpage4 "compile --page --rounds 10 --warm 7 --order B" svc,base base,svc
