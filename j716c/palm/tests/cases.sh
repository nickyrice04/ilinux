#!/bin/bash
# What happens when the installed file is good, missing or broken; on another board; with damaged reports.
cd "$(dirname "$(readlink -f "$0")")"; P=../kmod/result/hid-magicmouse-palm.ko; R=../eyelinux-palm.conf
id() { readelf -n "$1" | awk '/Build ID/{print $3}'; }
ORIG=$(id /usr/lib/modules/7.3.0-1-58-ARCH/kernel/drivers/hid/hid-magicmouse.ko); NEW=$(id $P)
one() { # expected driver, expected palm axis, label, arguments
  local want=$1 axis=$2 label=$3; shift 3
  flock -w 900 ../../lab.lock timeout 238 systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 -p CPUQuota=200% -p TasksMax=64 python3 -I vm.py "$@" >/dev/null
  local got; got=$(grep -o 'driver=[0-9a-f]*' out/$1.log | cut -d= -f2); local a; a=$(grep -o 'tool_axis=[01]' out/$1.log)
  local f; f=$(grep -cE 'WARNING:|BUG:|Oops|Unable to handle|refcount_t' out/$1.log)
  [ "$got" = "$want" ] && [ "$a" = "tool_axis=$axis" ] && [ "$f" = 0 ] && grep -q '^T done' out/$1.log && grep -q 'keyboard apple' out/$1.log && r=ok || r=FAILED
  printf '%-7s %s (%s driver, %s, kernel faults %s)\n' $r "$label" "$([ "$got" = "$ORIG" ] && echo original || { [ "$got" = "$NEW" ] && echo new || echo "${got:-no}"; })" "$a" "$f"
}
one $NEW 1 "installed as apply.sh does it"           rule-good  x --no-scenes --rule $R --file $P
one $ORIG 0 "file missing, or a newer kernel"         rule-none  x --no-scenes --rule $R
one $ORIG 0 "file cut short"                          rule-cut   x --no-scenes --rule $R --file bad/cut.ko
one $ORIG 0 "file built for another kernel"           rule-other x --no-scenes --rule $R --file bad/other-kernel.ko
one $ORIG 0 "file needs something the kernel lacks"   rule-sym   x --no-scenes --rule $R --file bad/missing-symbol.ko
one $NEW 0 "new driver on another Mac: no palm rule" board      $P --no-scenes --board apple,j714c
one $NEW 1 "20,000 damaged or random reports"         garbage    $P --garbage 20000
grep -A3 "S after garbage" out/garbage.log | head -3
