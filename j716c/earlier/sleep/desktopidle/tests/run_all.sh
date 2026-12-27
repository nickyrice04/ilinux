#!/usr/bin/env bash
# Every offline check as one CPU-only job on fixtures. Nothing live is measured.
# Run it as
#   nice -n 19 bash tests/run_all.sh
# The log goes to results/run-<stamp>.log.
set -u
cd "$(dirname "$0")/.."
mkdir -p results build
stamp=$(date +%Y%m%d-%H%M%S)
log=results/run-$stamp.log
{
	echo "== $(date '+%F %T %Z') desktopidle run_all (nice $(nice))"
	echo "== guard"
	bash ../bench/guard.sh || { echo "guard refused"; exit 3; }
	echo "== observer tests (fixtures only)"
	python3 -I -B tests/test_wakeobs.py -v 2>&1
	s1=$?
	echo "== observer mutants"
	bash tests/mutate.sh
	s2=$?
	echo "== candidate tests (private copies only)"
	if [ -f tests/test_candidate.sh ]; then bash tests/test_candidate.sh; s3=$?; else echo "no candidate"; s3=0; fi
	echo "== status tests=$s1 mutants=$s2 candidate=$s3"
	[ "$s1" -eq 0 ] && [ "$s2" -eq 0 ] && [ "$s3" -eq 0 ]
} 2>&1 | tee "$log"
rc=${PIPESTATUS[0]}
echo "log: $log (exit $rc)"
exit "$rc"
