#!/bin/bash
# storage.sh: read latency against pause length, listing a folder of 100,000 files, and unpack/copy/delete of many small files. Quiet machine, under the lock.
cd "$(dirname "$0")"; [ "${LAB:-}" ] || exec flock -w 3000 ../lab.lock env LAB=1 timeout -k 10 200 systemd-run --user --scope -q -p MemoryMax=8G -p MemorySwapMax=0 -p TasksMax=64 -- "$0" "$@"
python3 -B -c "import sys; sys.path.insert(0,'../clock'); from quiet import settle; print('{\"quiet\":%s}' % str(list(settle(1.2,66,25))).replace('True','true').replace('False','false'))"
lab/qd1 scratch/big.bin; D=scratch/many; mkdir -p $D
python3 - <<'P'
import os, time, json
D='scratch/many'; t=lambda: time.perf_counter()*1e3
a=t(); [os.close(os.open(f'{D}/file-{i:06d}.txt', os.O_CREAT|os.O_WRONLY, 0o600)) for i in range(100000)]; b=t(); print(json.dumps(dict(create_100k_ms=round(b-a))))
import subprocess as sp
for how,c in (('names',['ls','-U',D]),('sorted',['ls',D]),('long',['ls','-l',D])):
    r=[]
    for _ in range(5): a=t(); sp.run(c,stdout=sp.DEVNULL,env={**os.environ,'LC_ALL':'C.UTF-8'}); r.append(round(t()-a,1))
    print(json.dumps({'ls_'+how+'_ms':r}))
a=t(); [os.unlink(e.path) for e in list(os.scandir(D))]; b=t(); print(json.dumps(dict(delete_100k_ms=round(b-a)))); os.rmdir(D)
P
