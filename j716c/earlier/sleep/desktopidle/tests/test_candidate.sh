#!/usr/bin/env bash
# Synthetic tests for tools/glass_ab.sh. Stub 'omarchy', 'wakeobs' and 'id'
# commands in a private scratch folder stand in for the real ones; nothing
# live is read or changed.
set -u
cd "$(dirname "$0")/.."
mkdir -p build
work=$(mktemp -d "$PWD/build/cand.XXXXXX")
trap 'rm -rf "$work"' EXIT
export STATE=$work/state LOG=$work/log
cat >"$work/omarchy" <<'EOF'
#!/usr/bin/env bash
echo "$*" >>"$LOG"
[ "$1 $2" = "bar background" ] || exit 9
if [ $# -eq 2 ]; then cat "$STATE"; exit 0; fi
printf '%s\n' "$3" >"$STATE"
EOF
cat >"$work/wakeobs" <<'EOF'
#!/usr/bin/env bash
s=$(cat "$STATE")
echo "wakeobs $s" >>"$LOG"
[ -n "${FAIL_ON:-}" ] && [ "$s" = "$FAIL_ON" ] && exit 1
g=100; [ "$s" = opaque ] && g=${OPAQUE_GPU:-50}
printf '{"mailbox_per_s": {"gpu": %s, "dcp": 1, "dcpext": 0, "other": 0}}\n' "$g"
EOF
mkdir -p "$work/rootbin"
printf '#!/bin/sh\necho 0\n' >"$work/rootbin/id"
chmod +x "$work/omarchy" "$work/wakeobs" "$work/rootbin/id"
export OMARCHY=$work/omarchy WAKEOBS_CMD="bash $work/wakeobs" SETTLE=0
pass=0 fail=0
check() { # name condition...
	local name=$1; shift
	if "$@"; then echo "ok    $name"; pass=$((pass + 1)); else echo "FAIL  $name"; fail=$((fail + 1)); fi
}
reset() { printf '%s\n' "$1" >"$STATE"; : >"$LOG"; unset FAIL_ON OPAQUE_GPU; }

reset glassy
out=$(bash tools/glass_ab.sh --seconds 10 2>&1); rc=$?
check "dry run exits 0" test $rc -eq 0
check "dry run touches nothing" test ! -s "$LOG"
check "dry run says so" grep -q 'dry run' <<<"$out"

reset glassy
out=$(bash tools/glass_ab.sh --seconds 10 --out-dir "$work/o1" --yes 2>&1); rc=$?
check "A/B/A exits 0" test $rc -eq 0
expected=$'bar background\nwakeobs glassy\nbar background opaque\nwakeobs opaque\nbar background glassy\nwakeobs glassy'
check "A/B/A call order" test "$(cat "$LOG")" = "$expected"
check "A/B/A restores glassy" test "$(cat "$STATE")" = glassy
check "A/B/A writes three files" test "$(ls "$work/o1" | wc -l)" -eq 3
check "A/B/A reports a cost" grep -q 'costs GPU wakes' <<<"$out"

reset glassy; export OPAQUE_GPU=99
out=$(bash tools/glass_ab.sh --seconds 10 --out-dir "$work/o2" --yes 2>&1); rc=$?
check "no-difference verdict" grep -q 'no wake cost shown' <<<"$out"

reset glassy; export FAIL_ON=opaque
bash tools/glass_ab.sh --seconds 10 --out-dir "$work/o3" --yes >/dev/null 2>&1; rc=$?
check "failed B exits non-zero" test $rc -ne 0
check "failed B still restores glassy" test "$(cat "$STATE")" = glassy
check "failed B restore was the last call" test "$(tail -n 1 "$LOG")" = "bar background glassy"

reset opaque
bash tools/glass_ab.sh --seconds 10 --out-dir "$work/o4" --yes >/dev/null 2>&1; rc=$?
check "not glassy refuses" test $rc -eq 2
check "not glassy only reads" test "$(cat "$LOG")" = "bar background"
check "not glassy leaves state" test "$(cat "$STATE")" = opaque

reset glassy
PATH=$work/rootbin:$PATH bash tools/glass_ab.sh --seconds 10 --out-dir "$work/o5" --yes >/dev/null 2>&1; rc=$?
check "root refuses" test $rc -eq 2
check "root touches nothing" test ! -s "$LOG"

reset glassy
bash tools/glass_ab.sh --seconds 5 --yes >/dev/null 2>&1; rc=$?
check "short window refused" test $rc -eq 2
check "short window touches nothing" test ! -s "$LOG"

echo "candidate tests: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
