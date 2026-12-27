#!/usr/bin/env bash
# Every offline check, plus one live read-only audit, as one job. Run it as
#   nice -n 19 bash tests/run_all.sh
# The log goes to results/run-<stamp>.log; the live audit to evidence/.
set -u
cd "$(dirname "$0")/.."
mkdir -p results evidence build
stamp=$(date +%Y%m%d-%H%M%S)
log=results/run-$stamp.log
{
	echo "== $(date '+%F %T %Z') gpuidle run_all (nice $(nice))"
	echo "== guard"
	bash ../bench/guard.sh || { echo "guard refused"; exit 3; }
	echo "== auditor tests"
	python3 -I -B tests/test_gpuaudit.py -v 2>&1
	s1=$?
	echo "== auditor mutants"
	bash tests/mutate.sh
	s2=$?
	echo "== policy model"
	python3 -I -B tests/test_gfx_model.py -v 2>&1
	s3=$?
	echo "== live audit (read-only)"
	python3 -I -B tools/gpuaudit.py --json > "evidence/gpuaudit-$stamp.json"
	s4=$?
	python3 -I -B tools/gpuaudit.py --facts "evidence/gpuaudit-$stamp.json" \
		| tee "evidence/gpuaudit-$stamp.txt"
	echo "live audit exit $s4 (1 means a leak was found)"
	echo "== status tests=$s1 mutants=$s2 model=$s3"
	[ "$s1" -eq 0 ] && [ "$s2" -eq 0 ] && [ "$s3" -eq 0 ]
} > "$log" 2>&1
s=$?
echo "run_all status $s, log $log"
exit $s
