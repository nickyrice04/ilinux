"""Compare x264 code generation and transient CPU affinity, preserving every compressed byte."""
from pathlib import Path
import argparse,collections,json,os,statistics as st,sys,time
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from trial import capture,need,line,metrics,encode,ffmpeg,sha
from compiler import codec_build
AFFINITY='/usr/bin/taskset'
TASKHASH='9f270b650e33fc39d1806efbfa46bec47c0866dbf5c1d2ade0bc43b0fcd4d64c'
# policy letter, code generation, allowed CPU numbers for this process tree only
VARIANTS={
    'S': ('S','system',''), 'H': ('H','system',''),
    'B': ('S','local',''), 'F': ('H','local',''), 'J': ('J','local',''),
    'C': ('H','plain',''),
    'E': ('H','local','0-11'), 'M': ('H','local','6-17'),
    'U': ('H','system','0-11'), 'P': ('H','plain','0-11'),
    'Q': ('J','local','0-11'), 'D': ('S','local','0-11'),
    'W': ('H','candidate','0-11'), 'Z': ('H','installed','0-11'),
    'R': ('H','local','0-3,6-9,12-17'), 'T': ('H','local','0-4,6-10,12-17'),
    'N': ('H','local','0-5,6-11,12-15'),
}
def prefix(key):
    mode,build,mask=VARIANTS[key]
    if build in ('candidate','installed'):
        p=D/'x264/ffmpeg.py' if build=='candidate' else Path.home()/'.local/bin/eyelinux-ffmpeg'
        return [str(p),'--efficient']
    if build=='system':args=[encode.FF[0]]
    elif build=='local':args=[str(Path.home()/'.local/bin/eyelinux-ffmpeg')]
    else:args=[ffmpeg.LOADER,'--library-path',str(codec_build.module(build)/'run'),encode.FF[0]]
    return ([AFFINITY,'-c',mask] if mask else [])+args
def cmd(key):
    return prefix(key)+encode.FF[1:]
def validate(labels):
    need(0<len(labels)<=32 and set(labels)<=VARIANTS.keys(),'wrong sequence')
    need(sha(AFFINITY)==TASKHASH,'taskset changed')
    ffmpeg.verified_argv()
    info={}
    for tag in sorted(set(labels)):
        mode,build,mask=VARIANTS[tag]
        if build in codec_build.TARGETS:
            args=codec_build.verify(build)
            bind=[AFFINITY,'-c',mask] if mask else []
            need(cmd(tag)==bind+args+encode.FF[1:],'compiler arguments')
            binary=codec_build.module(build)/'run'/ffmpeg.SONAME
        elif build in ('candidate','installed'):
            from x264 import ffmpeg as test
            test.verified_argv()
            need(test.allowed_cpus()==set(range(12)),'unexpected assignment')
            p=Path(prefix(tag)[0])
            need(sha(p)==sha(D/'x264/ffmpeg.py'),'launcher changed')
            binary=p.resolve().parent/'selected'/ffmpeg.SONAME
            need(sha(binary)==test.CHECK[test.LIB/test.SONAME],'unexpected encoder')
        elif build=='system':binary=Path('/usr/lib')/ffmpeg.SONAME
        else:binary=ffmpeg.LIB/ffmpeg.SONAME
        info[tag]=dict(library=sha(binary),option=build,cpus=mask or 'all',mode=mode)
    return info
def describe(trace,e):
    key=e['tag']
    j=e['job']
    need(j['argv']==cmd(key) and e['code']==VARIANTS[key][0] and
         j['value']==encode.KNOWN,'different command or hash')
    a,b=j['begin'],j['end']
    need(5<b-a<20,'duration')
    rows=[x for x in trace if a-3.75<=x['t']<=max(a+24.45,b+7.45)]
    job=[x for x in rows if a<=x['t']<b]
    need(job and all(x['mode']==e['code'] for x in job),'profile changed')
    if e['code']=='S':
        need(all(x['high']==[1992,1992,1980] and x['request']==2100 for x in job),'unexpected boost')
    m=metrics(rows,j,24)
    need(m['restored_s'] is not None,'no recovery')
    m['fps']=2400/m['s']
    for i in range(3):m['cluster'+str(i)]=st.mean(v['groups'][i] for v in job)
    return m
def run(labels):
    info=validate(labels)
    with capture('placement') as r:
        folder=r.folder
        r.limit=76
        line(r.log,event='plan',sequence=labels,info=info,taskset=TASKHASH)
        for tag in labels:
            code=VARIANTS[tag][0]
            r.settle(code,5,58)
            start=max(0,len(r.obs)-47)
            job=r.run(cmd(tag),20)
            need(job['value']==encode.KNOWN,'different output')
            r.wait(max(job['begin']+24,job['end']+7)-time.monotonic()+.25,
                   lambda x:x['request']==x['applied']==2100)
            e=dict(event='encode',tag=tag,code=code,job=job)
            m=describe(r.obs[start:],e)
            line(r.log,**e,metrics=m)
            print(tag,*(f'{k}={m[k]:.3f}' for k in ('s','J','equal_J','C','cluster0','cluster1','cluster2')),flush=True)
        need(validate(labels)==info,'libraries changed')
    report(folder)
def report(folder):
    first,plan,*other,last=map(json.loads,(folder/'events.jsonl').read_bytes().splitlines())
    after=json.loads((folder/'complete').read_bytes())
    rows=list(map(json.loads,(folder/'data.jsonl').read_bytes().splitlines()))
    need(first['event']=='begin' and last['event']=='restored' and first['original']==last['mode'] and
         first['level']==last['level'] and plan['taskset']==TASKHASH and
         all(first['service'][k]==after[k]for k in ('MainPID','NRestarts')),'unverified service')
    need(all(r['ac']==1 and r['panel']==rows[0]['panel']>0 and max(r['C'],r['temp'])<76
             and -.5<r['age']<2.8 and not any(r['events'].get(k)for k in ('down','hard','sensor-lost'))
             for r in rows),'environment')
    cases=[]
    groups=collections.defaultdict(list)
    for e,key in zip((e for e in other if e['event']=='encode'),plan['sequence'],strict=True):
        need(key==e['tag'] and plan['info'][key]['mode']==e['code'],'job order')
        m=describe(rows,e)
        need(m==e['metrics'],'different integration')
        cases.append(dict(tag=key,**m))
        groups[key].append(m)
    med={k:{p:st.median(s[p] for s in v if s[p] is not None) for p in v[0]
            if any(s[p] is not None for s in v)} for k,v in groups.items()}
    data=dict(plan=plan,cases=cases,metrics=med,peak_C=max(r['C'] for r in rows),
              sources={p:sha(folder/p)for p in ('events.jsonl','data.jsonl','complete')})
    (folder/'report.json').write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
    for key,m in med.items():print(key,*(f'{k}={m[k]:.3f}'for k in ('s','J','equal_J','C')))
    return data
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('labels',nargs='?',default='SHFEMRTTRMEFHS')
    p.add_argument('--report',type=Path)
    a=p.parse_args()
    if a.report:report(a.report)
    else:run(a.labels)
