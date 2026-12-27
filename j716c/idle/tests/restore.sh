#!/bin/bash
# Kills ab.py while the B arm is on and checks that the undo ran. Uses a scratch file, not a live setting.
cd "$(dirname "$0")/.."; f=$PWD/tests/tmp/state; ok=0; export AB_TEST_LOCK=$PWD/tests/tmp/lock; mkdir -p tests/tmp; : > "$AB_TEST_LOCK"
for sig in KILL TERM INT; do
  echo A > "$f"
  setsid python3 -IB ab.py run custom --anyway --holds 2 --seconds 10 --settle 3 --on "echo B > $f" --off "echo A > $f" --read "cat $f" > tests/tmp/out-$sig 2>&1 &
  p=$!
  for i in $(seq 1 400); do [ "$(cat "$f")" = B ] && break; kill -0 $p 2>/dev/null || break; sleep .2; done
  seen=$(cat "$f"); kill -$sig $p; wait $p 2>/dev/null; sleep 1
  now=$(cat "$f"); [ "$seen" = B ] && [ "$now" = A ] && { echo "SIG$sig: B was on, restored"; ok=$((ok+1)); } || { echo "SIG$sig: FAILED (saw $seen, now $now)"; tail -5 tests/tmp/out-$sig; }
done
[ $ok = 3 ] || exit 1
# A signal while waiting for the lock must end the program and leave A.
echo A > "$f"; flock "$AB_TEST_LOCK" sleep 6 & sleep .5
python3 -IB ab.py run custom --anyway --holds 2 --seconds 10 --settle 3 --on "echo B > $f" --off "echo A > $f" --read "cat $f" > tests/tmp/out-wait 2>&1 & p=$!
sleep 2; kill -TERM $p; s=$(date +%s); wait $p; e=$(( $(date +%s) - s )); wait
[ $e -le 2 ] && [ "$(cat "$f")" = A ] && echo "SIGTERM while waiting for the lock: stopped in ${e} s, still A" || { echo "waiting case FAILED ($e s)"; exit 1; }
