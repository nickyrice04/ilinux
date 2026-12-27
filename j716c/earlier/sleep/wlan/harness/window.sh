#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Run the WLAN checks one after another at nice 19 (the script renices
# itself; every step inherits it), inside an agreed CPU window. A step starts only before CUTOFF (HHMM, local time,
# default 0744); later steps are logged as skipped, never squeezed in.
#   harness/window.sh            (from summit/sleep/wlan)
# Log: results/window-<stamp>.log; exit status 1 if any step failed.
set -uo pipefail
renice -n 19 -p $$ >/dev/null
here=$(cd "$(dirname "$0")" && pwd)
W=$(dirname "$here")
cd "$W"
cutoff=${CUTOFF:-0744}
stamp=$(date +%Y%m%d-%H%M%S)
log=$W/results/window-$stamp.log
mkdir -p "$W/results"
status=0

step() {	# step <name> <command...>
	local name=$1; shift
	if (( 10#$(date +%H%M) >= 10#$cutoff )); then
		echo "== $(date +%T) SKIP $name (cutoff $cutoff)" | tee -a "$log"
		status=1
		return
	fi
	echo "== $(date +%T) START $name: $*" | tee -a "$log"
	local t0=$SECONDS rc
	"$@" >>"$log" 2>&1
	rc=$?
	echo "== $(date +%T) END $name rc=$rc ($((SECONDS - t0)) s)" | tee -a "$log"
	(( rc == 0 )) || status=1
}

patchcheck() {
	local d=$W/build/patchcheck
	rm -rf "$d"
	mkdir -p "$d/drivers/net/wireless/apple"
	cp -a "$W/src/58/centauri" "$d/drivers/net/wireless/apple/"
	chmod -R u+w "$d"
	(cd "$d" && patch -p1 --dry-run <"$W/patches/0001-centauri-t6050-port-95fa57581-power-save-to-build-58.patch") &&
	(cd "$d" && patch -p1 --no-backup-if-mismatch \
		<"$W/patches/0001-centauri-t6050-port-95fa57581-power-save-to-build-58.patch") &&
	(cd "$W/patches" && sha256sum -c 0001-centauri-t6050-port-95fa57581-power-save-to-build-58.patch.sha256) &&
	diff -r "$d/drivers/net/wireless/apple/centauri" "$W/src/port/centauri" &&
	echo "patchcheck: src/58 + patch == src/port"
}

kunits() {
	local r rc=0
	for r in 7e0a6da12 b66cdff4f 576754e89 95fa57581 main port; do
		echo "-- kunit_$r"
		"$W/build/harness/kunit_$r" || rc=1
	done
	return $rc
}

bash "$W/../bench/guard.sh" 2>&1 | tee -a "$log" || { echo "guard refused" | tee -a "$log"; exit 3; }
step kunit kunits
step patchcheck patchcheck
step replay-suite python3 -I -B "$W/tests/test_replay.py" --jobs 1
step mutate-kunit bash "$here/mutate.sh" kunit
step mutate-replay bash "$here/mutate.sh" replay
step replay-control python3 -I -B "$W/tests/test_replay.py" --binary "$W/build/harness/replay_port"
echo "== $(date +%T) done, status $status, log $log" | tee -a "$log"
exit $status
