"""Verify frame work and presentation separately, retaining discarded frames."""
from pathlib import Path
import math,os,statistics as st
import guard as g
from guard import LOG,need
import windows
import importlib.util
# Both the Mac benchmark and this lab have a desktop.py. Select the lab
# module explicitly without replacing the reference in sys.modules.
spec=importlib.util.spec_from_file_location('lab_desktop',Path(__file__).resolve().parents[1]/'desktop.py')
desktop=importlib.util.module_from_spec(spec)
spec.loader.exec_module(desktop)

APP=LOG/'cadence/client'
SHA='1438e76eec045a6082b07af327ab1bc2755e0679d71705c6e7ed770004536848'
def pair(a):return zip(a,a[1:])
def pct(a,f=.99):
    return round(sorted(a)[max(0,math.ceil(f*len(a))-1)],3) if a else None
def check(fields,driver,load):
    header,begin,stop,*rows,end=fields
    need([x['event'] for x in (header,begin,stop,end)]==['ready','start','end','complete'],'gate sequence')
    need((header['drive'],header['mode'],header['fixture'])==(driver,load,SHA),'unexpected clock or work')
    need(header['check']==(0 if load=='passive' else 3576079247),'tile reference error')
    t0,t1=end['start'],end['end']
    need(12e9<=(t1-t0)<12.15e9 and 0<end['cpu_ns']<12.15e9*18,'time range')
    need(end['commits']==len(rows) and len(rows)>0,'partial log')
    for i,r in enumerate(rows):
        need(r['i']==i and t0<=r['start']<=r['work']<=r['commit']<=t1,'commit order')
        need(r['lost'] in (0,1) and (r['lost']==1)==(r['shown']==0),'missing disposition')
        need(all(0<=r[x]<=r['work']-r['start'] for x in ['encode','submit','wait']),'work components')
        if load!='passive':need(r['encode']>0 and r['wait']>0,'missing GPU work')
    need(all(a['commit']<=b['start'] for a,b in pair(rows)),'record order')
    if driver=='timer':need(len(rows)+end['missed']==1440,'unaccounted timer tick')
    if driver=='still':
        need(len(rows)==1 and rows[0]['lost']==0,'static should present once')
        return dict(commits=1,presented=1,process_ms=end['cpu_ns']/1e6,updates_after_initial=0)
    # Include commits in the middle 10 seconds regardless of presentation outcome.
    middle=[r for r in rows if t0+10**9<=r['commit']<t0+11*10**9]
    shown=[r for r in middle if not r['lost']]
    need(len(middle)>100 and len(shown)>100,'timing or layer not active')
    gaps=[(b['commit']-a['commit'])/1e6 for a,b in pair(middle)]
    timestamps=[r['shown'] for r in shown]
    deltas=[(b-a)/1e6 for a,b in pair(timestamps)]
    latency=[(r['shown']-r['commit'])/1e6 for r in shown]
    reliable=min(latency)>=0 and max(latency)<500 and min(deltas)>=0
    result=dict(commits=len(middle),presented=len(shown),discarded=len(middle)-len(shown),
                skipped_full=end['missed'],commit_hz=len(middle)/10,feedback_hz=len(shown)/10,
                unique_timestamps=len(set(timestamps)),commit_gap_p99_ms=pct(gaps),
                valid_time=reliable,precommit_timestamps=sum(v<0 for v in latency),
                process_ms=round(end['cpu_ns']/1e6,3),flags=sorted({r['flags'] for r in shown}),
                refresh_ns=st.median(r['period'] for r in shown))
    if reliable:
        result.update(delta_p50_ms=pct(deltas,.5),delta_p99_ms=pct(deltas),
                      commit_to_present_p50_ms=pct(latency,.5),commit_to_present_p99_ms=pct(latency),
                      over_one_and_half_intervals=sum(v>12.5 for v in deltas))
    result.update(work_p50_ms=pct([(r['work']-r['start'])/1e6 for r in middle],.5),
                  work_p99_ms=pct([(r['work']-r['start'])/1e6 for r in middle]),
                  work_over_8ms=sum(r['work']-r['start']>1e9/120 for r in middle))
    for x in ('encode','submit','wait'):result[x+'_p50_us']=pct([r[x]/1000 for r in middle],.5)
    return result
def ensure_empty(number=None):
    need(g.COHORT=='awake' and os.getenv('LAB_QUIET'),'require idle lab only')
    desktop.display()
    w=desktop.read('activeworkspace')
    need(w['windows']==0 and (number is None or w['id']==number),'spare desktop in use')
    return w['id']
def run(s,kind):
    number=ensure_empty()
    cases={
        'idle':[('still','passive'),('frame','passive'),('timer','passive'),('timer','passive'),
                ('frame','passive'),('still','passive')],
        'loaded':[(clock,mode) for clock,mode in
                  [('frame','packed'),('timer','packed'),('frame','serial'),('timer','serial'),
                   ('timer','serial'),('frame','serial'),('timer','packed'),('frame','packed')]],
        'extra':[('frame',name) for name in ('drain','resident','resident','drain')]}
    records={}
    for index,(driver,load) in enumerate(cases[kind]):
        s.cool(threshold=60,minimum=4)
        ensure_empty(number)
        key=f'{driver}-{load}-{index}'
        s.job(key,[APP,driver,load,'--gate'],gate=True,tail=6,timeout=45)
        ensure_empty(number)
        row=check(windows.read(s.root/(key+'.out')),driver,load)
        records[key]=row
        print(key,'commits',row['commits'],'shown',row['presented'],'CPU ms',row['process_ms'],flush=True)
    return dict(cadence=records)
