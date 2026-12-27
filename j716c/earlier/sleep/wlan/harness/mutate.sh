#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Mutate the port's decision code and check that the host-run checks catch
# each mutant. Mutants are copies under build/mut; the port is never edited.
#   harness/mutate.sh kunit     upstream KUnit ps_* cases
#   harness/mutate.sh replay    replay invariants and scenario expectations
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
W=$(dirname "$here")
mode=${1:-kunit}
src=$W/src/port/centauri/t6050/centauri_wifi.c
test=$W/src/port/centauri/t6050/centauri_wifi_test.c
CFLAGS=(-std=gnu11 -O1 -g -Wall -Wextra -Werror -Wno-unused-function -Wno-unused-parameter
	-fsanitize=address,undefined -fno-sanitize-recover=all -fno-strict-overflow)
# name:::old:::new  (old must occur exactly once in the port; \n is a newline)
mutants=(
	'long-exchange:::#define PS_EXCHANGE_TIME msecs_to_jiffies(100):::#define PS_EXCHANGE_TIME (2 * HZ)'
	'one-way-exchange:::exchange = last && now - last <= PS_WINDOW;:::exchange = last != 0;'
	'no-restart-pending:::if (READ_ONCE(wifi->ps_suppressed) || atomic_read(&wifi->ps_pending)):::if (READ_ONCE(wifi->ps_suppressed))'
	'no-restore-recheck:::	if (atomic_read(&wifi->ps_pending))\n		mod_delayed_work(system_percpu_wq, &wifi->ps_work, 0);\n}:::}'
	'keep-stale-tx:::	WRITE_ONCE(wifi->ps_tx.last_unicast, 0);\n:::'
	'ignore-user-off:::	if (!READ_ONCE(wifi->ps_user))\n		return;\n	activity = ps_activity:::	activity = ps_activity'
	'exchange-renews-long:::		wifi->ps_long_hold = false;\n			wifi->ps_until = now + PS_EXCHANGE_TIME - age;:::		wifi->ps_long_hold = true;\n			wifi->ps_until = now + PS_IDLE_TIME;'
	'no-rate-renewal:::	    (wifi->ps_long_hold && elapsed &&:::	    (false && elapsed &&'
	'burst-threshold-off-by-one:::	if (window->frames < PS_BUSY_FRAMES):::	if (window->frames <= PS_BUSY_FRAMES)'
	# (Widening the age < PS_EXCHANGE_TIME test is an equivalent mutant: the
	# time_after() test beside it already rejects stale pairs; see WLAN.md.)
	'exchange-ignores-age:::			wifi->ps_until = now + PS_EXCHANGE_TIME - age;:::			wifi->ps_until = now + PS_EXCHANGE_TIME;'
)
caught=0 survived=0
for m in "${mutants[@]}"; do
	name=${m%%:::*}; rest=${m#*:::}; old=${rest%%:::*}; new=${rest#*:::}
	d=$W/build/mut/$name
	mkdir -p "$d"
	OLD=$old NEW=$new python3 -I -B -c '
import os, sys
src = open(sys.argv[1]).read()
old = os.environ["OLD"].replace("\\n", "\n")
new = os.environ["NEW"].replace("\\n", "\n")
if src.count(old) != 1:
    sys.exit("mutant does not apply exactly once: " + sys.argv[3])
open(sys.argv[2], "w").write(src.replace(old, new))
' "$src" "$d/centauri_wifi.c" "$name"
	if [[ $mode == kunit ]]; then
		python3 -I -B "$here/extract_ps.py" "$d/centauri_wifi.c" "$test" > "$d/generated.h"
		nice -n 19 ${CC:-gcc} "${CFLAGS[@]}" -I"$d" -I"$here" "$here/kunit_run.c" "$here/shim.c" -o "$d/kunit"
		if "$d/kunit" > "$d/kunit.log" 2>&1; then
			echo "mutant $name: SURVIVED"; survived=$((survived + 1))
		else
			echo "mutant $name: caught ($(grep -c '^not ok' "$d/kunit.log") failing case runs)"; caught=$((caught + 1))
		fi
	else
		python3 -I -B "$here/extract_ps.py" "$d/centauri_wifi.c" > "$d/generated.h"
		nice -n 19 ${CC:-gcc} "${CFLAGS[@]}" -DHARNESS_REV="\"mut-$name\"" -I"$d" -I"$here" \
			"$here/replay.c" "$here/shim.c" -o "$d/replay" -lm
		if python3 -I -B "$W/tests/test_replay.py" --binary "$d/replay" > "$d/replay.log" 2>&1; then
			echo "mutant $name: SURVIVED"; survived=$((survived + 1))
		else
			echo "mutant $name: caught"; caught=$((caught + 1))
		fi
	fi
done
echo "$caught caught, $survived survived"
[[ $survived == 0 ]]
