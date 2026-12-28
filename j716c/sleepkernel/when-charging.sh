#!/bin/bash
# Waits for the charger (up to 3 hours), then builds. The guard in limit.py stops a step when power, heat or memory is not right; then it cools down and goes on.
cd "$(dirname "$(readlink -f "$0")")"
for ((i = 0; i < 1080; i++)); do [ "$(cat /sys/class/power_supply/macsmc-ac/online)" = 1 ] && break; sleep 10; done
[ "$(cat /sys/class/power_supply/macsmc-ac/online)" = 1 ] || { echo "no charger for 3 hours, nothing built"; exit 3; }
echo "charger found $(date +%T)"
for s in objects all stage; do
  for try in 1 2 3 4; do
    if python3 -IB build.py $s > work/$s.txt 2>&1; then echo "$s done $(date +%T), try $try"; tail -3 work/$s.txt; continue 2; fi
    echo "$s stopped $(date +%T), try $try: $(tail -1 work/$s.txt)"; grep -qE 'guard|start cool' work/$s.txt || exit 1
    sleep 75
  done
  echo "$s did not finish"; exit 1
done
