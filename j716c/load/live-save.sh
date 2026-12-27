#!/bin/bash
# live-save.sh: does another disk scheduler or a smaller dirty limit keep small saves quick while many small files or a copy are being written?
#
# ROOT: "sudo -n" changes, for about 10 s at a time: the disk scheduler of nvme0n1, and vm.dirty_bytes / vm.dirty_background_bytes.
#       Each change is made with the load stopped, after a sync and once the disk queue is empty. All are put back on exit or on any signal.
#       If this script is killed outright, a small helper process puts them back.
# HANG RISK: low, not zero. Switching the scheduler briefly pauses all disk requests. Save open work first.
# LIMITS: one lock hold under 4 minutes. Writes at most 40 GB in total: it stops itself before that, and prints the bytes written.
#         Under 5 GB of files in ./save-files, a folder only this script uses, removed before the lock is released. Stops at the first unexpected kernel message.
# CLOSED, December 23, 2026: change nothing. Real run 34.9 GB, three rounds, all settings restored. Small files: slowest tenth 33-40 ms with every setting.
#         Copy: a smaller dirty limit gave a median of 35 ms against 45 and 51 with today's settings, no more than chance does here, and it made the usual
#         small-file save slower (30 against 9 and 15 ms). The disk schedulers made no difference. Do not run this again for this question.
# FLAW:   two of the 15 copy rounds (mq-deadline 39 saves, none 26, the others 7-9) went on timing long after the slow part. Those later saves took 4-13 ms, as on
#         an idle drive, and made both settings look 5 times faster in the median. The rows carry no time stamps, so why those copies ended late is not known.
#         "show" now compares the same number of first saves from every round. The timing loop itself is not changed.
# READING IT: with identical settings one rehearsal gave p90 31-34 ms for small files, but medians of 10-20 ms. Judge small files by p90, in all three rounds.
#             Copy has only 7-10 saves per round and medians of 38-58 ms by chance alone: it can show a halving, nothing finer.
# Run as the desktop user:  ./live-save.sh       show the last results again:  ./live-save.sh show
set -u; ME=$(realpath "$0"); cd "$(dirname "$ME")"; Q=${Q:-/sys/block/nvme0n1/queue}; V=${V:-/proc/sys/vm}; SUDO=${SUDO-sudo -n}; O=${OUT:-runs/live-save.jsonl}; BUDGET=${BUDGET:-40}; D=$PWD/save-files
# "again" repeats today's settings: the gap between "now" and "again" is what chance alone does.
ORDERS=("now none mq-deadline dirty64 again" "again dirty64 mq-deadline none now" "mq-deadline again now dirty64 none")
sched() { grep -oE '\[[a-z-]+\]' $Q/scheduler | tr -d '[]'; }
put() { [ -z "${STUB:-}" ] || [[ $1 != */scheduler ]] || set -- "$1" "none mq-deadline [$2] bfq"; printf %s "$2" | $SUDO tee "$1" >/dev/null; }
quiet() { timeout 20 sync; local n=0 i; for i in $(seq 200); do [ "$(tr -s ' ' < $Q/../inflight | sed 's/^ //')" = "0 0" ] && n=$((n+1)) || n=0; [ $n -ge 3 ] && return 0; sleep .05; done; return 1; }
back() { # S0 W0 D0 B0 KR KW: only writes what differs. Waits for an idle queue, but restores even if it never comes.
  [ "$(<$V/dirty_bytes)" = "$3" ] || put $V/dirty_bytes "$3"; [ "$(<$V/dirty_background_bytes)" = "$4" ] || put $V/dirty_background_bytes "$4"
  [ "$(sched)" = "$1" ] || { quiet || echo "disk queue never went idle, restoring anyway"; put $Q/scheduler "$1"; }
  [ "$(<$Q/wbt_lat_usec)" = "$2" ] || put $Q/wbt_lat_usec "$2"
  [ "$5" = - ] || { [ "$(<$Q/iosched/read_lat_nsec)" = "$5" ] || put $Q/iosched/read_lat_nsec "$5"; [ "$(<$Q/iosched/write_lat_nsec)" = "$6" ] || put $Q/iosched/write_lat_nsec "$6"; }; }
state() { echo "scheduler $(sched), wbt $(<$Q/wbt_lat_usec), dirty $(<$V/dirty_bytes)/$(<$V/dirty_background_bytes)"; }
case ${1:-} in
guard) p=$2; shift 2; while kill -0 $p 2>/dev/null; do sleep .5; done; systemctl --user stop savelab-load.scope 2>/dev/null; back "$@"; find $D -delete 2>/dev/null; exit ;;
show) exec python3 - "$O" <<'P'
import collections, json, sys
g = collections.defaultdict(lambda: collections.defaultdict(list))
for l in open(sys.argv[1]): d = json.loads(l); g[d['load'], d['arm']][d['round']].append(d['ms'])
print(f"{'load':7}{'setting':13}{'n':>4}{'p50':>8}{'p90':>8}{'p95':>8}{'max':>8} ms   slowest tenth starts at, per round")
for (l, a), r in sorted(g.items()):
    n = [len(y) for y in r.values()]; k = min(len(y) for (m, _), q in g.items() if m == l for y in q.values()) if l == 'copy' else None; r = {i: y[:k] for i, y in r.items()}
    x = sorted(v for y in r.values() for v in y); p = lambda q, x=x: x[min(len(x) - 1, int(q * len(x)))]
    print(f"{l:7}{a:13}{len(x):4}{p(.5):8.1f}{p(.9):8.1f}{p(.95):8.1f}{x[-1]:8.1f}      {'  '.join(f'{sorted(y)[int(.9 * len(y))]:.1f}' for y in r.values())}{f'   first {k} of {n} saves' if k else ''}")
P
;; esac
[ "$(id -u)" != 0 ] || { echo "run as the desktop user"; exit 2; }
[ "${LAB:-}" ] || exec flock -w 3000 ../lab.lock env LAB=1 timeout -k 60 175 "$ME"
START=$(awk '$3=="nvme0n1"{print $10*512}' /proc/diskstats)
$SUDO true || { echo "sudo -n is not available"; exit 3; }
gb() { awk -v s=$START '$3=="nvme0n1"{printf "%.1f", ($10*512-s)/1e9}' /proc/diskstats; }
kmsg() { sudo -n dmesg | grep -vE 'UFW|audit|wlp1s0f0|centauri|ane_|elevator|io scheduler' | tail -1; }
S0=$(sched); W0=$(<$Q/wbt_lat_usec); D0=$(<$V/dirty_bytes); B0=$(<$V/dirty_background_bytes); KR=-; KW=-
[ "$S0" = kyber ] && { KR=$(<$Q/iosched/read_lat_nsec); KW=$(<$Q/iosched/write_lat_nsec); }
[ -n "$S0" ] && [ "$D0" -gt 0 ] && [ "$B0" -gt 0 ] || { echo "settings are not in the form this script can restore exactly. Nothing changed."; exit 3; }
echo "before: $(state)"; OLD=("$S0" "$W0" "$D0" "$B0" "$KR" "$KW"); FLAG=$D/busy
endload() { rm -f $FLAG; systemctl --user stop savelab-load.scope 2>/dev/null; [ -z "$LOAD" ] || wait $LOAD 2>/dev/null; LOAD=; find $D/out -mindepth 1 -delete 2>/dev/null; }
finish() { trap '' INT TERM HUP; endload; back "${OLD[@]}"; echo "after:  $(state)"; find $D -delete 2>/dev/null; echo "written: $(gb) GB to the whole drive since the start, test files and other programs included"; [ -z "$GUARD" ] || kill $GUARD 2>/dev/null; }
LOAD=; GUARD=; trap finish EXIT; trap 'exit 130' INT TERM HUP; mkdir -p $D/out runs; : > "$O"; M0=$(kmsg)
setsid "$ME" guard $$ "${OLD[@]}" >/dev/null 2>&1 & GUARD=$!
KT=/home/omarchy/Projects/eyelinux/summit/sleep/upstream/src58/linux-84734bd09c79f298a478c7483a1ba611621d6964
job() { systemd-run --user --scope -q --collect --slice=loadapp.slice -p MemorySwapMax=0 "$@"; }
saves() { job -p MemoryMax=256M -- lab/where "$D" "$@" | sed "s/^{/{\"load\":\"$load\",\"arm\":\"$a\",\"round\":$r,/" >> "$O"; }
job -p MemoryMax=8G -- bash -c "head -c ${SIZE:-1500000000} /dev/zero | openssl enc -aes-128-ctr -pass pass:x -nosalt -pbkdf2 2>/dev/null > $D/copy.src; cp -r --reflink=always $KT $D/tree"
[ -s $D/copy.src ] && [ -f $D/tree/Makefile ] || { echo "could not make the test files"; exit 3; }
# Saves are timed only while the copy is running. The first version also timed the deleting in between, and chance decided how much of each a cell saw.
during() { load=$1; shift; touch $FLAG; { job --unit=savelab-load -p MemoryMax=90G -p TasksMax=8 -- "$@"; rm -f $FLAG; } >/dev/null 2>&1 & LOAD=$!; saves 300 4096 $GAP $FLAG; endload; }
for ((r = ${FIRST:-0}; r < ${ROUNDS:-3}; r++)); do for a in ${ORDERS[r]}; do
  awk -v w=$(gb) -v b=$BUDGET 'BEGIN{exit !(w + 3 > b)}' && { echo "STOP: write budget nearly used"; exit 5; }
  quiet || { echo "STOP: the disk queue did not go idle, not switching"; exit 4; }
  back "${OLD[@]}"; case $a in none|mq-deadline) put $Q/scheduler $a; [ "$(sched)" = $a ] || { echo "STOP: $a was not accepted"; exit 4; } ;; dirty64) put $V/dirty_background_bytes 16777216; put $V/dirty_bytes 67108864 ;; esac
  GAP=15 during small cp -r --reflink=never $D/tree $D/out/tree; quiet || { echo "STOP: the disk queue did not go idle"; exit 4; }
  GAP=5 during copy cp --reflink=never $D/copy.src $D/out/copy.bin
  M=$(kmsg); [ "$M" = "$M0" ] || { echo "STOP: new kernel message: $M"; exit 4; }
done; done
"$ME" show
