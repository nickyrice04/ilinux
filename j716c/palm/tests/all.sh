#!/bin/bash
# Original, patched and upstream driver through the same scenes, then the table. About 20 s a driver.   ./all.sh [random hands]
cd "$(dirname "$(readlink -f "$0")")"; N=${1:-300}
run() { flock -w 900 ../../lab.lock timeout 238 systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 -p CPUQuota=200% -p TasksMax=64 python3 -I vm.py "$@" | grep -E "driver=|abs=|done|K .*(WARN|BUG|Oops)"; }
run installed installed --fuzz $N
run palm ../kmod/result/hid-magicmouse-palm.ko --fuzz $N
run upstream ../kmod/result/hid-magicmouse-upstream.ko --fuzz $N --dt 'apple,touch-states;'
python3 -I compare.py out/installed.log out/palm.log out/upstream.log
