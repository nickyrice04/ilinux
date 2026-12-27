#!/bin/bash
# supervise.sh NAME SECONDS COMMAND...: run one command that uses the engine, under the lab lock and a watcher that ends it at
# the first surprise. Results in results/NAME-*.json. SECONDS is at most 220, so the lock is never held for four minutes.
set -u
here=$(dirname "$(realpath "$0")")
[ $# -ge 3 ] && [ "$2" -le 220 ] || { sed -n '2,3s/^# //p' "$0"; exit 2; }
exec 9<"$here/../lab.lock"; flock -w 1500 9 || { echo "the lab lock stayed busy"; exit 2; }
exec systemd-run --user --scope --quiet --collect -p MemoryMax=3G -p MemorySwapMax=0 -p TasksMax=256 -p RuntimeMaxSec=$(($2 + 30)) -- \
  "$here/env/venv/bin/python" -I -B -c "import sys; sys.path.insert(0, sys.argv.pop(1)); import supervise; sys.exit(supervise.main())" "$here/live" "$@"
