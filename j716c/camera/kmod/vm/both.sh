#!/bin/bash
# Installed module, then the fixed one, each under its own hold of the lab lock.
cd "$(dirname "$(readlink -f "$0")")"
L=../../../lab.lock
for p in "installed /usr/lib/modules/7.3.0-1-58-ARCH/kernel/drivers/media/platform/apple/isp/apple-isp.ko" "fixed ../result/apple-isp-fixed.ko"; do
  set -- $p
  flock -w 1500 $L timeout -k 5 238 systemd-run --user --scope -q -p MemoryMax=4G -p CPUQuota=200% -p TasksMax=64 python3 -I run.py $1 $2 > $1.out 2>&1
  echo "$1 rc=$?"
done
