#!/bin/bash
# Each mutation breaks one property of the s2idle WD2 net; host_wdnet must fail on every one.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
src=${1:-$root/build/wdnet/b/drivers/soc/apple}
rc=0
mutate() {
	local name=$1 old=$2 new=$3 dir=$root/build/wdnet/mut-$1
	rm -rf "$dir"
	mkdir -p "$dir"
	cp "$src/sleep.c" "$src/sleep-s2idle-wdt.h" "$dir/"
	OLD=$old NEW=$new python3 -I -B -c '
import os, sys
p = sys.argv[1]
s = open(p).read()
old, new = os.environ["OLD"], os.environ["NEW"]
assert s.count(old) == 1, old
open(p, "w").write(s.replace(old, new))' "$dir/sleep-s2idle-wdt.h"
	"$here/run.sh" "$dir" > "$dir/out.txt" 2>&1 || true
	local n
	n=$(grep -c ' FAIL ' "$dir/out.txt" || true)
	if ! grep -q ' checks, ' "$dir/out.txt"; then
		echo "mutation $name: did not build or run, see $dir/out.txt"; rc=1
	elif (( n == 0 )); then
		echo "mutation $name: NOT caught"; rc=1
	else
		echo "mutation $name: caught, $n failed checks"
	fi
}
mutate no-park $'barked = apple_sleep_s2idle_net_disarm(s, route);\n\t\tsleep_s2idle_net_parked = true;' \
	$'sleep_s2idle_net_parked = true;'
mutate no-route $'writel((val & ~AON_WDT_ROUTE) | AON_WDT_ROUTE_RESET, route);' $'(void)val;'
mutate no-handback $'\tapple_sleep_wdt_end(s->wdt);\n' $'\n'
mutate no-unpark $'\t\tapple_sleep_s2idle_net_arm(s, route);\n\t\tsleep_s2idle_net_parked = false;' \
	$'\t\tsleep_s2idle_net_parked = false;'
mutate no-route-restore $'\twritel(sleep_s2idle_route_saved, route);\n\t(void)readl(route);\n\treturn barked;' \
	$'\t(void)route;\n\treturn barked;'
mutate default-on $'if (!secs || !route || !READ_ONCE(sleep_s2idle_net_ready))' $'if (!secs || !route)'
exit $rc
