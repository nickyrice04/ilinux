#!/bin/bash
# The 09:55-10:00 CPU job (no GPU, no shared lock): query fixture, then the compile test, one after the other,
# at nice 19 on CPU 0, in private tmpfs under /run/user, 2 GiB address-space cap, everything cut at 09:59:30.
set -u
here=$(cd "$(dirname "$0")" && pwd)
deadline=$(date -d 'today 09:59:30' +%s)
ulimit -v 2097152
w=$(mktemp -d "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/nf-query.XXXXXX")
echo "== query fixture $(date +%T)"
timeout $((deadline - $(date +%s))) nice -n 19 taskset -c 0 "$here/query/run_q.sh" "$w"
echo "query fixture rc $?"
rm -rf "$w"
echo "== compile test $(date +%T)"
nice -n 19 taskset -c 0 "$here/compile_test.sh" "$deadline"
echo "compile test rc $? at $(date +%T)"
