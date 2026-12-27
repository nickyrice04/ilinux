#!/usr/bin/env bash
# Recompute the December 13 records from the private lab. No live workload or device changes.
set -euo pipefail
umask 077
cd "$(dirname -- "$0")/.."
checkfile=overnight/results/aggregates.sha256
sha256sum --quiet --check "$checkfile"
run_report() {
    local file=$1
    shift
    printf 'Rechecking %s\n' "$file"
    /usr/bin/python3 -I -B "overnight/$file.py" "$@" >/dev/null
}
run_report review
run_report ordered
run_report idle_results
run_report development --replay
for report in score tuning qualify replication expense; do
    run_report "qwen/$report"
done
sha256sum --quiet --check "$checkfile"
printf '%s\n' 'Completed measurement replay. All recorded aggregate checksums match.'
