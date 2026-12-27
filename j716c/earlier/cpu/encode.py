"""Compare system energy through completion and at equal time for the same software encode."""
from pathlib import Path
import sys
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from lab import *
from compare import temporary,privilege,lease,payload,contextlib,ceiling
import argparse
from analyze import records,medians
FF=('/usr/bin/ffmpeg -nostdin -v error -f lavfi -i testsrc2=size=1920x1080:rate=30 '
    '-frames:v 2400 -c:v libx264 -threads 16 -preset medium -crf 20 -f hash -hash sha256 -').split()
KNOWN='SHA256=c3ac57683f66981c6595002f750a72d64f95e047d72bc2f264780cc06d13431f'
ORDER=['2100','2304','2652','3000','3500','3500','3000','2652','2304','2100']
def preflight():
    sanity();payload()
    need(hashlib.sha256(Path(FF[0]).read_bytes()).hexdigest()=='fc5db7b88a2a96e9a9036fbc9533d8b3ec16abbc31526b285e996ae1d81b9fcd','different ffmpeg')
def validate_encode(args,v):
    need(args==FF and v==KNOWN,'encoded output differs from the December 12 reference')
def decode(x):return x.decode('ascii').strip()
def evidence(m,r):
    v=r['job'];validate_encode(v['argv'],v['output'])
    t0=r['start'];t1=v['end'];mode=r['mode']
    need(r['restored'] and 0<=v['begin']-t0<1.5 and 5<t1-t0<23,'measurement failed')
    use=[q for q in m if t0<=q['t']<=t1]
    end=ceiling.PLAN.get(mode,BASE)
    steady=[q for q in use if tuple(q['maximum'])==end]
    need(len(steady)>=18 and all(tuple(q['maximum'])==end and q['request']==int(mode)*1000 for q in use[-10:]),'job never stabilized')
    if mode!='2100':
        need(t0<r['fast_at']<t1 and t1<=r['stock_at']<t1+6.5,'missing transition')
    need(all(q['request']==2100000 and tuple(q['maximum'])==BASE for q in m if t1+6.5<q['t']<=t1+7),'missing stock')
    a=window(m,t0,t1+7);b=window(m,t0,t0+24)
    base=window(m,t0-2.5,t0)
    need(min(a['updates'],b['updates'])>10,'inactive meter')
    return dict(total_s=t1-t0,compute_s=t1-v['begin'],through_J=a['J'],fixed_J=b['J'],
        peak_C=max(a['peak'],b['peak']),pre_W=base['W'],above_pre_J=a['J']-base['W']*a['s'],
        to_limits_s=r['fast_at']-t0 if r['fast_at'] else 0,
        stock_after_s=r['stock_at']-t1 if r['stock_at'] else 0,
        sampled_steady_s=steady[-1]['t']-steady[0]['t'])
def one(s,mode):
    need(mode in ORDER,'mode not in trial')
    s.rest(3.2,lambda q:q['C']<62)
    need(thermal.original(),'stock required')
    ctx=temporary(s,mode,prewarm=False) if mode!='2100' else contextlib.nullcontext((None,0))
    t0=clock()
    with ctx as (pulse,_):
        v=s.run(FF,22,validate_encode,decode)
        if pulse:pulse.stop()
        s.rest(max(7.15,t0+24.15-clock()))
    row=dict(start=t0,job=v,mode=mode,restored=thermal.original(),
        fast_at=pulse.fast_at if pulse else None,stock_at=pulse.restored_at if pulse else None)
    row['stats']=evidence(s.rows,row)
    return row
def replay(folder):
    rows,m=records(folder)
    if folder.name.startswith('encode-'):need([r['mode']for r in rows]==ORDER,'changed schedule')
    else:need(folder.name.startswith('media-') and [r['mode']for r in rows]==['2100'],'unknown schedule')
    groups={}
    for r in rows:
        v=evidence(m,r)
        need(v==r['stats'],'invalid energy')
        groups.setdefault(r['mode'],[]).append(v)
    data=dict(values=groups,medians={k:medians(v) for k,v in groups.items()})
    for k,v in data['medians'].items():
        print(k,'%.2f s, %.2f J with recovery, %.2f J in 24s, %.1f C'%(v['total_s'],v['through_J'],v['fixed_J'],v['peak_C']))
    tmp=folder/'report.new'
    with tmp.open('x')as f:json.dump(data,f,indent=2,allow_nan=False)
    tmp.replace(folder/'report.json')
    return data
def run(trial):
    opts=ORDER if trial else ['2100']
    with Session('encode' if trial else 'media')as s:
        for i,mode in enumerate(opts):
            print('Encode',i+1,'of',len(opts),'request',mode,flush=True)
            r=one(s,mode)
            s.record(**r)
            print('%.2f s, %.1f J with recovery, %.1f J over 24s, peak %.1f C. Hash and stock verified.'%
               tuple(r['stats'][k]for k in ('total_s','through_J','fixed_J','peak_C')),flush=True)
        s.rest(0,lambda x:x['C']<64)
        s.done()
    return replay(s.folder)
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    opts=parser.add_mutually_exclusive_group(required=True)
    for flag in ('check','control','trial'):opts.add_argument('--'+flag,action='store_true')
    opts.add_argument('--report',type=Path)
    args=parser.parse_args()
    if args.report:
        p=args.report.resolve(strict=True)
        need(p.parent==D/'runs','local results only')
        replay(p);return
    with lease(args.trial):
        preflight()
        if args.check:
            print('Ready. Verified controller, encoders, panel, AC and CPU.');return
        if args.trial:
            print('10 encodes at stock through 3.5 GHz on AC. Ctrl+C cancels.',flush=True)
            privilege();preflight()
        run(args.trial)
        print('All encodes match the known SHA256. Original settings verified.')
if __name__=='__main__':
    signals()
    try:main()
    except KeyboardInterrupt:sys.exit('Cancelled. '+('Stock verified.' if thermal.original() else 'Run sudo ilinux-cpu safe'))
    except (OSError,sp.SubprocessError,RuntimeError)as exc:sys.exit('Stopped. '+str(exc))
