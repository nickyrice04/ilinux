#!/bin/bash
# rehearse-save.sh: live-save.sh against stand-in settings files in ./stub. The real scheduler and dirty limits are never written; the loads and saves are real.
set -u; cd "$(dirname "$(realpath "$0")")"; [ "${HELD:-}" ] || exec flock -w 3000 ../lab.lock env HELD=1 timeout -k 60 225 "$PWD/rehearse-save.sh" "$@"
F=$PWD/stub; reset() { mkdir -p $F/queue/iosched $F/vm; echo "none mq-deadline [kyber] bfq" > $F/queue/scheduler; echo 2000 > $F/queue/wbt_lat_usec; echo 2000000 > $F/queue/iosched/read_lat_nsec; echo 10000000 > $F/queue/iosched/write_lat_nsec; echo 268435456 > $F/vm/dirty_bytes; echo 67108864 > $F/vm/dirty_background_bytes; echo "       0        0" > $F/inflight; }
now() { cat $F/queue/scheduler $F/queue/wbt_lat_usec $F/queue/iosched/* $F/vm/* | tr -d '\n '; }
export Q=$F/queue V=$F/vm SUDO= STUB=1 LAB=1 OUT=runs/rehearsal-stops.jsonl; reset; W=$(now)
check() { [ "$(now)" = "$W" ] && echo "   restored: yes" || echo "   restored: NO $(now)"; }
trap 'rm -rf "$F"' EXIT; export SIZE=1000000   # tiny test file for the stop and signal checks
echo "1. busy queue: must stop before switching"; echo "       0        3" > $F/inflight; ./live-save.sh; echo "   exit $?"; echo "       0        0" > $F/inflight; check
echo "2. budget used up: must stop"; BUDGET=2 ./live-save.sh; echo "   exit $?"; check
for sig in TERM KILL; do echo "3. SIG$sig while mq-deadline is set"; FIRST=2 ./live-save.sh & p=$!; for _ in $(seq 400); do grep -q '\[mq-deadline\]' $F/queue/scheduler && break; sleep .1; done; grep -q '\[mq-deadline\]' $F/queue/scheduler && echo "   mq-deadline seen"; kill -$sig $p; wait $p 2>/dev/null; echo "   exit $?"; sleep 6; check; ls -d save-files 2>/dev/null; done
[ "${1:-}" = stops ] && exit
echo "4. one full round of the three"; t=$SECONDS; unset SIZE; export OUT=runs/rehearsal.jsonl; ROUNDS=1 ./live-save.sh; echo "   exit $?, $((SECONDS - t)) s"; check
