#!/bin/bash
# bigsave.sh LABEL: the 64 MiB save without fsync that summit/system/ioforeground modelled as 11 ms idle and about 150 ms during a fast copy. Measured, idle, copy, copy, idle.
set -u; cd "$(dirname "$(realpath "$0")")"; [ "${LAB:-}" ] || exec flock -w 3000 ../lab.lock env LAB=1 timeout -k 10 150 "$PWD/bigsave.sh" "$@"
trap 'systemctl --user stop loadlab-load.scope 2>/dev/null; find scratch/out -mindepth 1 -delete; rm -f scratch/save.txt' EXIT; mkdir -p scratch/out
one() { (for i in $(seq 12); do echo "plain $PWD/scratch 1 67108864"; echo "plain $PWD/scratch 1 1048576"; done; echo quit) | env -u WAYLAND_DISPLAY systemd-run --user --scope -q --collect --slice=loadapp.slice -p MemoryMax=8G -- bash -c 'while read -r l; do echo "$l"; sleep .5; done | lab/probe' | grep plain | sed "s/^{/{\"load\":\"$1\",\"dirty_kb\":$(awk '/^Dirty/{print $2}' /proc/meminfo),/" >> runs/$L.jsonl; }
L=$1; one idle; systemd-run --user --scope -q --collect --unit=loadlab-load --slice=loadapp.slice -p MemoryMax=90G -p MemorySwapMax=0 -p TasksMax=600 -- lab/loads.sh copy "$PWD/scratch" >/dev/null 2>&1 & sleep 3; one copy; one copy; systemctl --user stop loadlab-load.scope; sleep 8; one idle
python3 - runs/$L.jsonl <<'P'
import collections, json, sys
g = collections.defaultdict(list)
for l in open(sys.argv[1]):
    d = json.loads(l); g[d['load'], len(g[d['load'], 'n']) % 2].append(sum(d['plain'][0])); g[d['load'], 'n'].append(0)
for (l, k), v in g.items():
    if k != 'n': v.sort(); print(l, '64 MiB' if k == 0 else '1 MiB', 'n', len(v), 'p50', v[len(v) // 2], 'p90', v[len(v) * 9 // 10], 'max', v[-1])
P
