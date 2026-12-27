#!/bin/bash
# Every offline check of summit/sleep/external, as one nice-19 job.
#   bash tests/run_all.sh        log: results/run-<stamp>.log
set -u
E=$(cd "$(dirname "$0")/.." && pwd)
renice -n 19 -p $$ >/dev/null
mkdir -p "$E/results"
LOG="$E/results/run-$(date +%Y%m%d-%H%M%S).log"
status=0
step() {   # name, command...
	local name=$1; shift
	echo "== $(date +%H:%M:%S) $name" | tee -a "$LOG"
	"$@" >>"$LOG" 2>&1; local rc=$?
	echo "== $(date +%H:%M:%S) $name rc=$rc" | tee -a "$LOG"
	[ $rc -eq 0 ] || status=1
}
step guard bash "$E/../bench/guard.sh"
step extaudit-tests python3 -I -B "$E/tests/test_extaudit.py" -v
step extaudit-mutants bash "$E/tests/mutate.sh"
step auss-model python3 -I -B "$E/tests/test_auss_model.py" -v
step dtbcheck bash "$E/tools/dtbcheck.sh"
step patch-applies bash -c "cd '$E/build' && rm -rf pc && mkdir -p pc/arch/arm64/boot/dts && cp -a '$E/../upstream/src58/linux/arch/arm64/boot/dts/apple' pc/arch/arm64/boot/dts/ && cd pc && patch -p1 --dry-run < '$E/patches/0001-arm64-dts-apple-t6050-let-AUSS-power-gate-when-routers-are-idle.patch' && patch -p1 -s < '$E/patches/0001-arm64-dts-apple-t6050-let-AUSS-power-gate-when-routers-are-idle.patch' && diff -r arch/arm64/boot/dts/apple '$E/src58/arch/arm64/boot/dts/apple' && echo 'src58 == build 58 + patch' && cd .. && rm -rf pc"
echo "status $status, log $LOG" | tee -a "$LOG"
exit $status
