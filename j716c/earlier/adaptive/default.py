"""Observe a real session for over half an hour with no policy writes.

All jobs are ordinary processes with the same CPU affinity as the login.
Each cycle includes 45 s of paced work and 15 s of setup and recovery.
"""
import argparse,collections,json,os,sys,time,statistics as st
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from trial import capture,c,need,sha,line,validate_fixed,fixed_cmd,metrics
import mixed
import decline
# The older CPU lab has a different verify.py on the import path.
sys.path.insert(0,str(D))
import verify
import residency

# The Mac reference has exactly 30 work intervals using a single CPU
# worker plus four GPU chains. Multi-worker tests live in mixed.py.
ORDER=['H1']*30
DURATION=45
PERIODS=mixed.MAC.with_name('periods.jsonl')
PERIODS_PIN='96a06d999a6eada181298a3916dcf5ec2801bc63c4ff57ef107555e545b43032'
DAILY=(3240,3696)
def mac_periods():
    """Check the Mac aggregate against the 30 independently saved period summaries."""
    need(sha(PERIODS)==PERIODS_PIN,'changed Mac period reference')
    m=json.loads(mixed.MAC.read_bytes())['metrics']
    periods=[v for v in map(json.loads,PERIODS.read_bytes().splitlines()) if v['plan']=='mixed']
    need(len(periods)==30 and all(v['system']=='macos' and v['protocol']==1 and v['period']==i+1 and
          v['scheduled']==v['on_time']+v['late']+v['skipped']==5400 and v['cycle_system_J']>0
          for i,v in enumerate(periods)),'Mac periods')
    totals={k:sum(v[k]for v in periods)for k in ('on_time','late','skipped','cycle_system_J')}
    need(all(m[k]['median']==totals[k]for k in ('on_time','late','skipped')) and
         abs(1000*totals['on_time']/totals['cycle_system_J']-m['on_time_per_kJ']['median'])<1e-6,
         'Mac totals differ')
    names=('blocks_s','cycle_system_J','response_us_p99','work_system_W','high_C')
    def med(a):return {k:st.median(q[k]for q in a) for k in names}
    need(all(abs(v-m['worker' if k=='blocks_s' else k]['median'])<1e-6 for k,v in med(periods).items()),
         'Mac reference median mismatch')
    return dict(source=PERIODS_PIN,totals=totals,mean_W=totals['cycle_system_J']/1800,
                first5=med(periods[:5]),last5=med(periods[-5:]))
def stamp():
    result={}
    controls=[(c.MODE,(b'H',)),(c.SINGLE,(b'1',b'2')),(c.WAKE,(b'1',))]
    if c.TIMING.exists():controls.append((c.TIMING,(b'0',b'1',b'2')))
    for p,s in controls:
        info=p.stat()
        b=p.read_bytes()
        need(b in s,'unexpected selection')
        result['timing' if p==c.TIMING else p.name]=[b.decode(),info.st_ino,info.st_mtime_ns,info.st_ctime_ns]
    return result
def snapshot():
    need(Path(verify.__file__).resolve()==D/'verify.py','wrong service verifier')
    status=verify.verify()
    need(status['selection']=='adaptive' and status['single_mhz'] in DAILY and status['wake'] and
         status['power']=='AC' and status['balanced'],'default settings not active')
    return dict(files=stamp(),services={name:[v['MainPID'],v['NRestarts']]for name,v in status['services'].items()},
                display=status['display'],animations=status['animations'],portal=status['portal'])
def settled(t):
    return t['high']==[1992,1992,1980] and t['request']==t['applied']==2100
def transitions(items,trace):
    """Count actual rises and returns, including any renewed desktop activity."""
    recoveries=[]
    at_end=[]
    for item in items:
        j=item['job']
        a,b=j['begin'],j['end']
        end=item['kernel'][-1]['t']
        samples=[t for t in trace if b < t['t'] <= end]
        need(end-b>=6 and len(samples)>35,'missing quiet interval')
        at_end.extend(t for t in samples if t['t']>=end-4)
        if not any(a<=q['t']<=b and q['high'][0]>1992 for q in trace):
            continue
        delay=next((t['t']-b for t in samples if settled(t)),None)
        need(delay is not None,'no return in recovery')
        recoveries.append(delay)
    need(at_end,'empty tail')
    return dict(jobs=len(items),rose_and_returned=len(recoveries),
                median_return_s=st.median(recoveries) if recoveries else None,
                max_return_s=max(recoveries,default=None),
                tail_samples=len(at_end),
                stock_tail_pct=100*st.mean(settled(x)for x in at_end),
                minimum300_tail_pct=100*st.mean(x['low']==[300]*3 for x in at_end),
                median_tail_W=st.median(x['W']for x in at_end))
def comparison(group,events):
    total=mixed.summary(group)
    mac=json.loads(mixed.MAC.read_bytes())
    need(mac['plan']=='mixed' and mac['system']=='macos' and mac['protocol']==1,'Mac control')
    m=mac['metrics']
    rows=total['totals']
    need(len(group)==len(events)==m['worker']['n']==30 and rows['ticks']==162000 and
         rows['chains']==4*(rows['ticks']-rows['skipped']) and
         sum(m[k]['median']for k in ('on_time','late','skipped'))==162000,
         'unequal work or windows')
    timings=[e['job']['begin']for e in events]
    gaps=[v-u-60 for u,v in zip(timings,timings[1:])]
    need(min(gaps)>=0,'overlapping cycles')
    def ratio(a,k):return a/m[k]['median']
    def part(x):return {k:st.median(q[k]for q in x)for k in ('worker','cycle_system_J','response_us_p99')}
    v=total['medians']
    return dict(worker_rate_vs_mac=ratio(v['worker'],'worker'),
                system_efficiency_vs_mac=ratio(total['worker_efficiency'],'worker_efficiency'),
                timely_per_kJ_vs_mac=ratio(total['per_kJ'],'on_time_per_kJ'),
                response_p99_vs_mac=ratio(v['response_us_p99'],'response_us_p99'),
                worker_first5=part(group[:5]),worker_last5=part(group[-5:]),
                interval_overhead_s=sum(gaps),max_gap_s=max(gaps),
                mac_on_time_pct=100*m['on_time']['median']/rows['ticks'])
def ready(r,delay=1):
    r.wait(delay,lambda v:settled(v) and v['state']=='ready' and v['C']<58 and v['busy']<1.75,80)
def probe(r,task,label):
    threads=1 if task=='work' else 16
    index=max(0,len(r.obs)-55)
    args,horizon=fixed_cmd(task,threads)
    if task=='encode':need(args[args.index('-threads')+1]==str(threads),'different encoder threads')
    begin=residency.read()
    j=r.run(args,horizon-1)
    end=residency.read()
    validate_fixed(j,task,threads)
    r.wait(max(j['begin']+horizon,j['end']+7)-time.monotonic()+.22,settled)
    m=metrics(r.obs[index:],j,horizon)
    need(m['restored_s'] is not None,'missing probe recovery')
    line(r.log,event='probe',label=label,mode='H',kind=task,threads=threads,job=j,horizon=horizon,metrics=m,
         kernel=[begin,end,residency.read()])
    print(label,task,round(m['s'],3),'s',m['peak_MHz'],'MHz, back in',m['restored_s'],'s',flush=True)
def run():
    need(not any(k in os.environ for k in ('VK_DRIVER_FILES','VK_ICD_FILENAMES','LD_LIBRARY_PATH','LD_PRELOAD')),
         'check graphics environment')
    mac_periods()
    with capture('default') as r, decline.Observe(r):
        folder=r.folder
        r.limit=73
        initial=snapshot()
        def guard():
            need(r.stamp is None and stamp()==initial['files'],'selection changed')
        guard()
        # Checking installed services and the display can itself raise the limits.
        # Keep the entire trace and establish a verified stock baseline before work.
        source=mixed.sources()
        r.wait(.8,lambda q:len(r.obs)>=5 and all(settled(v) and v['state']=='ready' for v in r.obs[-5:]),30)
        guard()
        line(r.log,event='plan',order=ORDER,start=initial,source=source,settle_samples=len(r.obs))
        ready(r,6)
        for task in ['work','encode']:
            probe(r,task,'early')
            guard()
            ready(r,4)
        for i,tag in enumerate(ORDER):
            if r.obs[-1]['C']>=64 or not settled(r.obs[-1]):ready(r)
            cmd=mixed.argv(tag,DURATION)[1]
            pos=max(0,len(r.obs)-49)
            begin=residency.read()
            j=r.run(cmd,DURATION+6)
            end=residency.read()
            r.wait(max(0,j['begin']+60.06-time.monotonic()),settled,30)
            event=dict(event='cycle',tag=tag,code='H',i=i,job=j,kernel=[begin,end,residency.read()])
            m=mixed.measure(event,r.obs[pos:],DURATION)
            guard()
            line(r.log,**event,metrics=m)
            print(i+1,tag,round(m['worker']),'blocks/s',m['on_time'],'on time,',
                  round(m['peak_C'],1),'C',flush=True)
        ready(r,4)
        for task in ['work','encode']:
            probe(r,task,'late')
            guard()
            ready(r,4)
        final=snapshot()
        need(initial==final,'service or setup changed')
        line(r.log,event='unchanged',mode=r.start,level=r.burst,t=time.monotonic(),final=final)
    report(folder)
def report(folder):
    start,plan,*items,last=map(json.loads,(folder/'events.jsonl').read_bytes().splitlines())
    after=json.loads((folder/'complete').read_bytes())
    trace=list(map(json.loads,(folder/'data.jsonl').read_bytes().splitlines()))
    need(start['event']=='begin' and last['event']=='unchanged' and
         start['original']==last['mode']=='adaptive' and last['level']==start['level'] in DAILY and
         plan['start']['files']['level'][0]==str(c.BURSTS.index(start['level'])) and
         start['wake']=='1' and plan['source']==mixed.sources() and plan['start']==last['final']
         and plan['order']==ORDER and plan['event']=='plan' and
         all(after[k]==start['service'][k]for k in ('MainPID','NRestarts')),'session changed')
    need(c.TIMINGS[int(plan['start']['files'].get('timing',['0'])[0])]==start['timing'],
         'response selection differs')
    need(len(trace)>17500 and all(v['ac']==1 and v['panel']==trace[0]['panel']>0 and
         v['mode']=='H' and max(v['C'],v['temp'])<73 and max(v['high'])<=start['level'] and
         -.5<v['age']<2.8 and not any(v['events'].get(k)for k in ('sensor-lost','down','hard'))
         for v in trace) and settled(trace[-1]),'environment or final state')
    count=plan['settle_samples']
    need(5<=count<len(trace) and .8<=trace[count-1]['t']-start['t']<=32 and
         all(settled(v) and v['state']=='ready' for v in trace[count-5:count]) and
         trace[count-1]['t']+6<=items[0]['job']['begin'],'initial recovery or baseline not confirmed')
    need([e['event']for e in items]==['probe']*2+['cycle']*len(ORDER)+['probe']*2,'sequence')
    groups=collections.defaultdict(list)
    results=[]
    kernel=[]
    for e in items:
        j=e['job']
        a,b,tail=e['kernel']
        need(0<=j['begin']-a['t']<.2 and 0<=b['t']-j['end']<.2 and
             tail['t']>j['end']+6 and tail['t']<=last['t'],'counter coverage')
        kernel.append(dict(activity=e.get('label','mixed'),type=e.get('kind','cycle'),
                           **residency.stages(e['kernel'])))
    for i,(e,tag) in enumerate(zip(items[2:-2],ORDER,strict=True)):
        need(tag==e['tag'] and e['i']==i and e['code']=='H','cycle order')
        fact=mixed.measure(e,trace,DURATION)
        need(fact==e['metrics'],'cycle replay')
        groups[tag].append(fact)
    timing={}
    for e,(label,kind,n) in zip(items[:2]+items[-2:],[('early','work',1),('early','encode',16),
                                                        ('late','work',1),('late','encode',16)],strict=True):
        j=e['job']
        need(e['label']==label and e['kind']==kind and e['threads']==n and e['mode']=='H' and
             e['horizon']==fixed_cmd(kind,n)[1],'probe mismatch')
        validate_fixed(j,kind,n)
        fact=metrics(trace,j,e['horizon'])
        need(fact==e['metrics'] and fact['restored_s'] is not None,'probe replay')
        results.append(dict(label=label,kind=kind,start_s=j['begin']-start['t'],**fact))
        if label=='early':timing[kind]=j['begin']
        else:
            timing[kind]=j['begin']-timing[kind]
            need(timing[kind]>1800,'time separation')
    summary={k:mixed.summary(g) for k,g in groups.items()}
    out=dict(initial=plan['start'],probes=results,unchanged_seconds=last['t']-start['t'],separation=timing,
             setup_s=trace[count-1]['t']-start['t'],setup_peak_MHz=max(t['high'][0] for t in trace[:count]),
             metrics=summary,cycles=groups,comparison=comparison(groups['H1'],items[2:-2]),
             recovery=transitions(items,trace),mac_periods=mac_periods(),
             reductions=decline.review(trace,start['level']),
             controller_pct_one_core=(int(after['CPUUsageNSec'])-int(start['service']['CPUUsageNSec']))
                 *1e-7/(last['t']-start['t']),
             kernel=kernel,peak_C=max(t['C']for t in trace),
             fan_rpm=max(max(t['fans']) for t in trace),
             max_sample_gap=max(b['t']-a['t']for a,b in zip(trace,trace[1:])),
             sources={s:sha(folder/s) for s in ('complete','events.jsonl','data.jsonl')})
    (folder/'report.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
    print('Unchanged seconds',round(out['unchanged_seconds'],2),'peak temperature',out['peak_C'])
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser()
    sel=p.add_mutually_exclusive_group(required=True)
    sel.add_argument('--run',action='store_true')
    sel.add_argument('--report',type=Path)
    a=p.parse_args()
    if a.run:run()
    else:report(a.report)
