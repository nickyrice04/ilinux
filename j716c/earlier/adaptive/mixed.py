"""Stress the host and GPU service loop. Use a separate label for every worker count.
Only the original 45/60 second one-worker protocol matches the macOS concurrency.
"""
import argparse, collections, json, math, os, statistics as st, sys, time
from pathlib import Path

D = Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from trial import capture, lab, line, need, recover, sha
import decline

TREE=Path.home()/'eyelinux'
BASE=TREE/'benchmarks/match'
ROOT=TREE/'build/night/pace'
MAC=lab.READOUT.with_name('mixed.json')
PIN={
    BASE/'pace.c':'a758a02cbff673893bc562c619772bb98ee58c1df4277511e939d98cc26a8c79',
    BASE/'submit/vulkan.c':'4e8fea080b02046b04f412cfc42ef5ada0a30ba03fbdb4cf99470836b3d637bb',
    BASE/'pace_report.py':'9be589c7a532754143d22129f1e5e293f8bde2fb7fcf6d02119ef1fa9e3f8672',
    BASE/'windows.py':'2542921cf5c8a45924acd2962368d4577e319a912d9dff58fa81b7b74d4c3781',
    BASE/'measure.py':'ca3cab900e9dcf693434753f824a27a24e03e9af45b221cf7a12ad2f03d18dd9',
    ROOT/'reference/pace':'199be6c08365254bd42573fef11ffd4fd72deb05eb2083b7ba0f0c8d086bc206',
    ROOT/'ordered/pace':'55b071e890149edbea820661b37c8e3c6e5f5faa56536647a2fa39a04a3306e9',
}
def sources():
    need(all(sha(k)==v for k,v in PIN.items()),'different native input')
    return {**{str(k.relative_to(TREE)):v for k,v in PIN.items()},'mixed.json':sha(MAC)}
sources()
sys.path.insert(0,str(BASE))
import pace_report
import windows

def argv(tag,seconds):
    need(len(tag)==2 and tag[0] in 'SHRBJ' and tag[1] in '012346' and seconds in (8,15,45),'unknown label')
    mode={'R':'H','B':'S'}.get(tag[0],tag[0])
    which='reference' if tag[0] in 'RB' else 'ordered'
    return mode,[str(ROOT/which/'pace'),str(seconds),tag[1],'default','4']

def gpu_progress(f,parts):
    # A sleeping device can expose stale agx_stats even across successful
    # submissions. The pinned executable selects integrated Apple Vulkan,
    # checks each stage and performs full array and guard checks each second.
    need(parts and all(0<q['ticks']<=120 for q in parts) and
         f['chains']==4*sum(q['ticks'] for q in parts) and
         f['gpu_host_us'][0]>0,'missing verified GPU submissions')

def measure(e,trace,seconds):
    code,cmd=argv(e['tag'],seconds)
    j=e['job']
    need(j['argv']==cmd and e['code']==code,'wrong command')
    h,parts,f=pace_report.validate(list(map(json.loads,j['value'].splitlines())))
    need(h['workers']==int(e['tag'][1]) and h['chains']==4 and h['policy']=='default' and
         h['backend']=='vulkan' and h['seconds']==seconds,'workload changed')
    gpu_progress(f,parts)
    start=j['begin']
    stop=start+seconds+15
    a=h['begin_ns']/1e9
    b=a+f['elapsed_ns']/1e9
    need(start<=a<b<=j['end']<=start+seconds+3,'cycle bounds')
    trace=[x for x in trace if start-4.1<=x['t']<=stop+.35]
    live=[x for x in trace if a<=x['t']<b]
    need(live and all(x['mode']==code for x in live),'mode changed')
    if code=='S':
        need(all(x['request']==x['applied']==2100 and x['high']==[1992,1992,1980] for x in live),'stock altered')
    item=lab.window(trace,a,b)
    entire=lab.window(trace,start,stop)
    # Use the Mac harness's integration routine independently on the raw
    # Linux watts. Do not manufacture a Mac device or telemetry record.
    paired,changes=windows.integral(windows.intervals(trace,start,stop),'W')
    need(changes>=12 and math.isclose(paired,entire['J'],rel_tol=1.e-10),'cycle integral differs')
    rest=lab.window(trace,stop-8,stop)
    reset=recover(trace,start,j['end'])
    need(reset['restored_s'] is not None and item['updates']>=min(6,seconds//2) and
         entire['updates']>=12,'missing CPU recovery or energy')
    ok=f['serviced']-f['miss']
    return dict(worker=f['blocks']/(b-a),blocks=f['blocks'],ticks=120*seconds,
        late=f['miss'],skipped=f['skipped'],on_time=ok,chains=f['chains'],
        counter_advanced=int(len({q['gpu_ns']for q in live if q['gpu_ns'] is not None})>1),
        response_us_p99=f['response_us'][2],wakeup_us_p99=f['wakeup_us'][2],
        gpu_host_us_p99=f['gpu_host_us'][2],cycle_system_J=entire['J'],work_system_W=item['W'],
        end_recovery_W=rest['W'],base_W=lab.window(trace,start-3,start)['W'],peak_C=entire['peak'],
        elevated=100*st.mean(r['high'][0]>1992 for r in live),
        extra=100*st.mean(r['high'][0]>2964 for r in live),
        pinned=100*st.mean(r['low']==r['high']for r in live),
        first_blocks=parts[0]['blocks'],last_blocks=parts[-1]['blocks'],**reset)

def run(order,seconds):
    hashes=sources()
    need(0<len(order)<=30,'unsupported count')
    for tag in order:argv(tag,seconds)
    need(not any(k in os.environ for k in ('VK_DRIVER_FILES','VK_ICD_FILENAMES','LD_LIBRARY_PATH','LD_PRELOAD')),
         'Vulkan or dynamic loader override')
    with capture('mixed') as r, decline.Observe(r):
        r.limit=76
        folder=r.folder
        line(r.log,event='plan',order=order,seconds=seconds,sources=hashes,observer=True)
        for i,tag in enumerate(order):
            code,cmd=argv(tag,seconds)
            if not i or tag!=order[i-1]:
                r.settle(code,6,57)
            elif r.obs[-1]['C']>=64:
                r.wait(.5,lambda x:x['C']<61)
            index=max(0,len(r.obs)-48)
            j=r.run(cmd,seconds+5)
            r.wait(max(0,j['begin']+seconds+15.05-time.monotonic()),
                   lambda x:x['applied']==x['request']==2100)
            e=dict(event='mixed',i=i,tag=tag,code=code,job=j)
            m=measure(e,r.obs[index:],seconds)
            line(r.log,**e,metrics=m)
            print(tag,*(f'{k}={m[k]:.2f}'for k in ('worker','on_time','response_us_p99','cycle_system_J',
                  'peak_C','elevated','extra')),flush=True)
    report(folder)
def summary(group):
    v={k:st.median(m[k] for m in group if m[k] is not None) for k in group[0]
       if any(m[k] is not None for m in group)}
    sums={k:sum(m[k]for m in group)for k in ('blocks','ticks','on_time','late','skipped','chains','cycle_system_J')}
    need(sums['on_time']+sums['late']+sums['skipped']==sums['ticks'],'service count')
    return dict(medians=v,totals=sums,n=len(group),worker_efficiency=sums['blocks']/sums['cycle_system_J'],
                per_kJ=1000*sums['on_time']/sums['cycle_system_J'],on_time_pct=100*sums['on_time']/sums['ticks'])
def report(folder):
    first,plan,*items,last=map(json.loads,(folder/'events.jsonl').read_bytes().splitlines())
    after=json.loads((folder/'complete').read_bytes())
    trace=list(map(json.loads,(folder/'data.jsonl').read_bytes().splitlines()))
    need(first['event']=='begin' and plan['event']=='plan' and last['event']=='restored' and
         first['original']==last['mode'] and last['level']==first['level'] and
         plan['sources']==sources() and all(after[k]==first['service'][k] for k in ('MainPID','NRestarts')),
         'service or inputs changed')
    need(all(t['ac']==1 and t['panel']==trace[0]['panel']>0 and max(t['C'],t['temp'])<76 and
             not any(t['events'].get(k)for k in ('down','hard','sensor-lost'))for t in trace),'environment')
    by=collections.defaultdict(list)
    events=[q for q in items if q['event']=='mixed']
    for i,(e,tag) in enumerate(zip(events,plan['order'],strict=True)):
        need(e['tag']==tag and e['i']==i,'different order')
        result=measure(e,trace,plan['seconds'])
        need(result==e['metrics'],'cycle changed')
        by[tag].append(result)
    totals={k:summary(g)for k,g in by.items()}
    data=dict(plan=plan,metrics=totals,cases=by,peak_C=max(t['C']for t in trace),
              mac={k:r['median'] for k,r in json.loads(MAC.read_bytes())['metrics'].items()},
              sources={p:sha(folder/p)for p in ('events.jsonl','complete','data.jsonl')})
    drops=decline.review(trace,first['level'])
    if plan.get('observer'):data['reductions']=drops
    else:need(not drops['count'],'unexpected stock hold')
    (folder/'report.json').write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
    for k,r in totals.items():
        print(k,round(r['medians']['worker'],1),'blocks/s',round(r['worker_efficiency'],2),'blocks/J',
              f"{r['totals']['on_time']}/{r['totals']['ticks']} on time")
    return data
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('sequence',nargs='?',default='S1,H1,H2,H2,H1,S1')
    p.add_argument('--seconds',type=int,choices=[8,15,45],default=45)
    p.add_argument('--report',type=Path)
    a=p.parse_args()
    if a.report:report(a.report)
    else:run(a.sequence.split(','),a.seconds)
