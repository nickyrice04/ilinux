#!/bin/bash
# Refuse heavy work unless on AC and the SoC die is cool. Read-only checks.
# MAX_DIE_C overrides the 75 C limit downwards only.
set -euo pipefail
limit=75
if [[ -n ${MAX_DIE_C-} ]] && (( MAX_DIE_C < limit )); then limit=$MAX_DIE_C; fi
ac=/sys/class/power_supply/macsmc-ac/online
[[ -r $ac && $(<"$ac") == 1 ]] || { echo "guard: not on AC, refusing" >&2; exit 3; }
die=
for z in /sys/class/thermal/thermal_zone*; do
  [[ $(<"$z/type") == macsmc_soc_die ]] && die=$(<"$z/temp")
done
[[ -n $die ]] || { echo "guard: no SoC die sensor, refusing" >&2; exit 3; }
(( die < limit * 1000 )) || { echo "guard: SoC die $((die / 1000)) C >= $limit C, refusing" >&2; exit 4; }
echo "guard: AC, SoC die $((die / 1000)) C"
