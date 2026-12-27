"""Inventory the already-pinned public toolchain. No extraction."""
from pathlib import Path
from collections import Counter
import hashlib,json,os,subprocess,sys,time
sys.path.insert(0,'/')
from guest import ready,check,emit
start=ready()
os.sched_setaffinity(0,{1})
os.nice(19)
p=Path('/opt/lean.tar.zst')
with p.open('rb') as f:
    sha=hashlib.file_digest(f,'sha256').hexdigest()
check(sha=='c8f0f8a3920e839718b1343e6781fd80a3e9b1024fbcd7078eb30f54e806b028')
groups=Counter()
counts=Counter()
largest=[]
proc=subprocess.Popen(['tar','--zstd','-tvf',str(p)],stdout=subprocess.PIPE)
total=0
for row in proc.stdout:
    check(len(row)<2048 and total<100000)
    total+=1
    mode,own,size,d,t,name,*extra=row.decode().split()
    check(mode[0] in '-dl' and name.startswith('lean-4.35.0-linux_aarch64/') and '..' not in name)
    parts=name.split('/')
    key='/'.join(parts[1:3])
    if key=='lib/lean':key='lean'+Path(name).suffix
    elif key.split('/')[0]!='lib':key=parts[1]
    elif 'clang' not in key:key='lib/other'
    n=int(size)
    groups[key]+=n
    counts[key]+=1
    if n>1<<26:largest.append((name,n))
check(proc.wait()==0)
emit('result',start=start,sha=sha,elapsed=time.monotonic()-start,groups=groups,counts=counts,large=largest)
