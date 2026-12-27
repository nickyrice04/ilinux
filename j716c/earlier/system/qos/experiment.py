"""Pinned short CPU comparisons on the 58 host only. No Makefile evaluation, no host outputs."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import secrets
import shlex
import statistics
import sys
import time

HERE=Path(__file__).resolve().parent
LAB=HERE.parent/'lab'
sys.path.insert(0,str(LAB))
from runner import Job, execute, init, observe
from guard import Monitor, Stop, need, lease
SUMMIT=HERE.parents[1]
K=SUMMIT/'dart/lab/linux'
OUT=K.parent/'build58'
P=SUMMIT/'toolchain/root/usr'
FILES=SUMMIT/'cpu/placement/files.json'
PAST=SUMMIT/'logs/place-lcocq4cx/rows.jsonl'
CASE=HERE/'guest_build.py'
EVIDENCE=HERE/'evidence'
PINS={
 FILES:'e108ce6c921d06c417874e5ac3fb3e45e6e60b9fc655b1bc349d4a0859e5bc12',
 PAST:'ca7d9b4e9d0aa94fec940f485b4e880b348d3beab0a79c600ce6f7db7cddb881',
 P/'bin/clang':'c5fc51f8cf2267e9e5486c10de58f4a53bda800d61d59ac8f6415f2ab1b4c1d4'}
# letter: eligible CPUs, max utilization, cgroup weight, concurrency
ARMS={'A':(18,1024,100,12),'B':(12,1024,100,12),'C':(18,754,100,12),
      'D':(14,1024,100,12),'E':(12,1024,30,12),'F':(18,1024,30,12)}
WILLIAMS=['ABDC','BCAD','CDBA','DACB']

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def pinned():
    for path,key in PINS.items():
        need(path.stat().st_size<=2<<20 and sha(path)==key,'input drift')
    spec=json.loads(FILES.read_bytes())
    result=[]
    for name,pins in spec.items():
        obj=OUT/name
        src=K/(name+'.c')
        cmd=obj.with_name('.'+obj.name+'.o.cmd')
        need(cmd==cmd.resolve() and src==src.resolve() and src.is_relative_to(K)
             and cmd.is_relative_to(OUT),'path')
        with cmd.open('rb') as f:line=f.readline(32768)
        need(hashlib.sha256(line).hexdigest()==pins['cmd'] and sha(src)==pins['source'],'object')
        head,sep,tail=line.decode().partition(' := ')
        flags=shlex.split(tail)
        need(head=='savedcmd_'+name+'.o' and sep and flags[0]=='clang' and
             flags[1].startswith('-Wp,-MMD,') and flags[-4:]==['-c','-o',name+'.o',str(src)] and
             flags.count('-o')==1,'argv')
        result.append([str(P/'bin/clang'),*flags[2:]])
    prior=[json.loads(line)['output']['outputs'] for line in PAST.read_bytes().splitlines()]
    need(len(prior)==8 and len(result)==len(prior[0])==16 and all(x==prior[0] for x in prior),'archive')
    return dict(inputs=result,digests=prior[0])

def suite(p,letter,repeat):
    cpus,clamp,weight,jobs=ARMS[letter]
    base=dict(**p,repeat=repeat)
    build=dict(**base,role='build',cpus=cpus,clamp=clamp,jobs=jobs,sequence=list(range(16))*repeat)
    edit=dict(**base,role='edit')
    mounts=tuple((x,str(x)) for x in (K,OUT,P))
    def one(params,memory,w,tasks):
        return Job(CASE,params,memory,w,tasks,mounts,str(OUT),str(P/'lib'))
    return [one(build,4096,weight,96),one(edit,1024,100,16),
            Job(CASE,dict(role='pulse',repeat=repeat),128,100,16)]

def settle(m):
    until=time.monotonic()+48
    while time.monotonic()<until:
        r=m.sample()
        need(r['capacity']>=98 and r['mode'] in ('H','A','S'),'unstable power')
        if r['t']>=6.5:
            group=[v for v in m.rows if v['t']>=r['t']-3.0]
            first=group[0]
            busy=(sum(r['ticks'])-sum(first['ticks']))/m.hz/(r['t']-first['t'])
            if (all(max(v['die'],v['soc'])<50000 and v['uw']<22_000_000 and abs(v['batt_uw'])<2_000_000
                    and v['brightness']==r['brightness'] and v['mode']==r['mode'] for v in group) and
                busy<1.5 and first['ctl']==r['ctl'] and r['ctl'] in ('ready','dark','display off','battery')):
                return
        time.sleep(.124)
    raise Stop('unable to settle')

def accept(rec,n):
    need(len(rec['jobs'])==3,'job count')
    b,e,p=[j['result'] for j in rec['jobs']]
    need(e['role']=='edit' and b['role']=='build' and p['role']=='pulse','guest roles')
    need(e['start']==p['start']==b['start'] and abs(b['start']-rec['start'])<1e-6,'synchronization')
    need(b['correct']==16*n and len(e['checks'])==2*n and len(p['late_us'])==120*n and
         max(e['end'],p['end'])<b['end'],'invalid overlap')
    return {'ms':round(b['seconds']*1000),'syntax_ms':round(sum(r[2] for r in e['checks'])*1000,3),
            'peak_mib':sum(j['finished']['usage']['memory.peak'] for j in rec['jobs'])>>20,
            'max_late_us':max(p['late_us']),'correct':b['correct']}

def dump(path,data):
    with path.open('x') as f:json.dump(data,f,separators=(',',':'),allow_nan=False);f.write('\n')

def main(opts):
    init()
    inputs=pinned()
    order=opts.order
    n=1 if opts.pilot else 3
    need(1<=len(order)<=4 and all(c in ARMS for c in order),'letter')
    if not opts.run:
        print('plan',order,n,'passes / 16 pinned units / 6 GiB aggregate ceiling')
        return
    EVIDENCE.mkdir(exist_ok=True)
    dest=EVIDENCE/(time.strftime('%Y%m%d-%H%M%S')+'-'+order+'-'+secrets.token_hex(3))
    dest.mkdir()
    started=time.monotonic()
    dump(dest/'plan.json',dict(order=order,repeats=n,created=time.time(),arms=ARMS,profile='build58',
        sources={p.name:sha(p) for p in (Path(__file__),CASE,*sorted(LAB.glob('*.py')))},
        inputs={p.name:k for p,k in PINS.items()}))
    print(dest.name,flush=True)
    last=0
    for i,letter in enumerate(order):
        need(time.monotonic()-started<240,'session length')
        if last:time.sleep(max(0,last+25-time.monotonic()))
        m=Monitor()
        data=dict(letter=letter,arm=ARMS[letter],idx=i,origin=m.origin,epoch=time.time(),
                  hz=m.hz,rows=m.rows,valid=False)
        try:
            with lease():
                settle(m)
                data['run']=execute(m,suite(inputs,letter,n),work=15,tail=9)
                last=data['run']['observed_end']
                data['summary']=accept(data['run'],n)
                data['valid']=True
            print(letter, data['summary'], 'die',max(r['die'] for r in m.rows),flush=True)
        except BaseException as e:
            data['stop']=str(e)[:128] if isinstance(e,Stop) else type(e).__name__
            raise
        finally:
            dump(dest/f'{i}-{letter}.json',data)
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('order')
    parser.add_argument('--pilot',action='store_true')
    parser.add_argument('--run',action='store_true')
    main(parser.parse_args())
