#!/bin/bash
# SPDX-License-Identifier: MIT
# The one guarded trial job (06:47-07:03 America/New_York, desktop user, no sudo):
#   ~/Projects/eyelinux/summit/webapps/runner/run_trial.sh             run the trial
#   ~/Projects/eyelinux/summit/webapps/runner/run_trial.sh --dry-run   guards and commands only, starts nothing
# Extra arguments go to trial.py (for example --modes default,angle-gl). All
# guards (window, shared lock, mains, SoC die < 60 C to start and <= 70 C while
# running, kernel GPU messages, Chromium GPU crashes, time budget) live in trial.py.
# Exit: 0 completed, 2 usage/tool error, 3 refused, 4 aborted. Evidence goes to
# summit/webapps/evidence/trial-<UTC time>/.
set -euo pipefail
HERE=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
ROOT=$(dirname "$HERE")
if ! (cd "$ROOT/fixtures" && sha256sum --quiet --strict -c SHA256SUMS); then
	echo "fixtures differ from SHA256SUMS; rebuild with fixtures/make_fixtures.sh" >&2
	exit 2
fi
cd "$ROOT"
exec python3 -I -B "$HERE/trial.py" "$@"
