#!/bin/bash
# The camera driver of 79, original and fixed, in a virtual machine with the real kernel 79. Same guest as summit/rollout/camera/kmod/vm.
cd "$(dirname "$(readlink -f "$0")")"; N=$(readlink -f ../..); V=$N/../camera/kmod/vm; mkdir -p work
sed -e "s/^REL = .*/REL = '7.3.0-1-79-ARCH'/" -e "s|^HERE = .*|HERE = Path('$PWD/work')|" -e "s|^SUMMIT = .*|SUMMIT = Path('$(readlink -f "$N/../..")')|" "$V/run.py" > work/run.py; cp "$V/init.c" work/
for p in "installed /usr/lib/modules/7.3.0-1-79-ARCH/kernel/drivers/media/platform/apple/isp/apple-isp.ko" "fixed $N/camera/apple-isp-79.ko"; do
  set -- $p
  flock -w 1500 "$N/../lab.lock" timeout -k 5 238 systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 -p CPUQuota=200% -p TasksMax=64 python3 -I work/run.py $1 $2 > work/$1.out 2>&1
  echo "$1 rc=$?"; python3 -Ic 'import json,sys; d=json.load(open(sys.argv[1])); print(*d["guest"],"faults: %s"%d["kernel_faults"],sep="\n  ")' work/out/$1.json
done
