#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Generate the extracted decision code of every revision and build the host
# binaries: kunit_<rev> (upstream KUnit ps_* cases, where the revision has
# them) and replay_<rev>. Host gcc, niced, one job; outputs in build/harness.
#   harness/build.sh            (from summit/sleep/wlan)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
W=$(dirname "$here")
out=$W/build/harness
mkdir -p "$out"
CFLAGS=(-std=gnu11 -O1 -g -Wall -Wextra -Werror -Wno-unused-function -Wno-unused-parameter
	-fsanitize=address,undefined -fno-sanitize-recover=all -fno-strict-overflow)
# Revisions: name, decision source, KUnit source.
revs=(
	"58 $W/upstream/58/centauri_wifi.c $W/upstream/58/centauri_wifi_test.c"
	"7e0a6da12 $W/upstream/7e0a6da12/centauri_wifi.c $W/upstream/7e0a6da12/centauri_wifi_test.c"
	"b66cdff4f $W/upstream/b66cdff4f/centauri_wifi.c $W/upstream/b66cdff4f/centauri_wifi_test.c"
	"576754e89 $W/upstream/576754e89/centauri_wifi.c $W/upstream/576754e89/centauri_wifi_test.c"
	"95fa57581 $W/upstream/95fa57581/centauri_wifi.c $W/upstream/95fa57581/centauri_wifi_test.c"
	"main $W/upstream/main/centauri_wifi.c $W/upstream/main/centauri_wifi_test.c"
	"port $W/src/port/centauri/t6050/centauri_wifi.c $W/src/port/centauri/t6050/centauri_wifi_test.c"
)
only=${1-}
for r in "${revs[@]}"; do
	read -r name wifi test <<<"$r"
	[[ -z $only || $only == "$name" ]] || continue
	d=$out/$name
	mkdir -p "$d"
	if grep -q 'KUNIT_CASE(ps_' "$test"; then
		nice -n 19 python3 -I -B "$here/extract_ps.py" "$wifi" "$test" > "$d/generated.h"
		nice -n 19 ${CC:-gcc} "${CFLAGS[@]}" -I"$d" -I"$here" "$here/kunit_run.c" "$here/shim.c" \
			-o "$out/kunit_$name"
	else
		nice -n 19 python3 -I -B "$here/extract_ps.py" "$wifi" > "$d/generated.h"
	fi
	if [[ -f $here/replay.c ]]; then
		nice -n 19 ${CC:-gcc} "${CFLAGS[@]}" -DHARNESS_REV="\"$name\"" -I"$d" -I"$here" \
			"$here/replay.c" "$here/shim.c" -o "$out/replay_$name" -lm
	fi
	echo "built $name"
done
