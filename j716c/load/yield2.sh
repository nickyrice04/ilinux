#!/bin/bash
# yield2.sh: the winner of yield.sh changes the compositor and the foreground app (short slices). Does it also work if only the build is touched?
# slong: a longer slice for the build, nothing else. bg30long: also moved beside the apps with weight 30 and no clock hint. bg30c50long: also capped. Same order and lengths as yield.sh.
cd "$(dirname "$0")"; B="compile --rounds 15 --warm 7 --order B"
./series.sh yield2 "$B" slong,bg30long bg30c50long,slong bg30long,bg30c50long
./series.sh yieldpage2 "compile --page --rounds 10 --warm 7 --order B" slong,bg30long,bg30c50long
