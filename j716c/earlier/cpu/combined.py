"""Test the normal user-facing load trigger and private software path together."""
import sys,os,threading,concurrent.futures as futures,argparse
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from lab import *
import balanced as b,encode,compare
from codec import ffmpeg
from analyze import records,medians
ORDER='ABCCBABCAACB'
MODES={'A':'2100','B':'2304','C':'2652'}
def args_for(label):
    need(label in MODES,'trial label')
    return list(encode.FF) if label=='A'else [str(D/'codec/ffmpeg.py')]+encode.FF[1:]
def validation(args,x):
    need(args in [args_for('A'),args_for('B')]and x==encode.KNOWN,'unexpected encoded output')
def check():
    b.preflight();encode.preflight()
    ffmpeg.verified_argv()
    sp.run([str(D/'codec/ffmpeg.py'),'--check'],timeout=5,check=True)
def evidence(m,r):
    label=r['label'];mode=MODES[label];j=r['job'];a=j['begin'];z=j['end']
    need(r['restored'] and mode==r['mode'] and j['argv']==args_for(label),'workload or limits')
    validation(j['argv'],j['output'])
    events=r['events']
    need(8<z-a<19 and all(v['request']==2100000 and tuple(v['maximum'])==BASE for v in m if z+6.5<v['t']<z+7),'stock recovery')
    if label=='A':
        need(not events and all(v['request']==2100000 and tuple(v['maximum'])==BASE for v in m if a<v['t']<z),'stock control')
    else:
        need([e[0]for e in events]==['request','active','stock light work'],'unexpected transitions')
        start,fast,restored=[e[1]for e in events]
        need(a<start<fast<z<restored<z+6.5,'timing of transitions')
        live=[x for x in m if fast+.05<x['t']<z-.05]
        need(len(live)>30 and all(tuple(q['maximum'])==b.guard.PLAN[mode] and q['request']==int(mode)*1000 for q in live),'clock drift')
    whole=window(m,a,z+7);fixed=window(m,a,a+24);base=window(m,a-2.5,a)
    need(min(whole['updates'],fixed['updates'])>10,'meter updates')
    return dict(seconds=z-a,job_J=whole['J'],fixed_J=fixed['J'],pre_W=base['W'],peak_C=max(whole['peak'],fixed['peak']),
        response_s=events[0][1]-a if events else 0,at_speed_s=events[1][1]-a if events else 0,
        stock_after_s=events[-1][1]-z if events else 0)
def case(s,label,live):
    mode=MODES[label]
    events=[]
    live.notice=lambda name:events.append([name,clock()])
    if label!='A':live.mode=mode
    s.rest(3.3,lambda x:x['C']<60.5 and (label=='A'or clock()>live.rule.until))
    need(thermal.original(),'need stock')
    cancel=threading.Event()
    def tick():need(not cancel.is_set(),'client ended')
    def guard(x):compare.check_step(x,mode,False)
    s.tick=tick
    if label!='A':s.check=guard
    try:
        def workload():
            try:
                j=s.run(args_for(label),21,validation,encode.decode)
                s.rest(max(7.13,j['begin']+24.14-clock()))
                return j
            finally:cancel.set()
        with futures.ThreadPoolExecutor(max_workers=1) as pool:
            result=pool.submit(workload)
            try:
                if label!='A':
                    # Controller exclusively on the main thread for signal-safe
                    # rollback. Work and meter run unprivileged on a second thread.
                    live.cancelled=cancel.is_set
                    live.session(21)
                j=result.result()
            except BaseException:
                cancel.set()
                raise
    finally:
        s.tick=s.check=None
        live.cancelled=None
    row=dict(label=label,mode=mode,job=j,events=events,restored=thermal.original())
    row['stats']=evidence(s.rows,row)
    return row
def replay(folder):
    rows,m=records(folder)
    need(''.join(r['label']for r in rows)==ORDER,'order or completion count')
    groups={}
    for r in rows:
        v=evidence(m,r)
        need(v==r['stats'],'meter mismatch')
        groups.setdefault(r['mode'],[]).append(v)
    med={k:medians(v) for k,v in groups.items()}
    # Compare within each consecutive trio, with every case represented.
    pairs=[]
    for i in range(0,len(rows),3):
        p={x['label']:x['stats']for x in rows[i:i+3]}
        need(set(p)==set(MODES),'invalid block')
        pairs.append({k:{name:p[k][name]-p['A'][name]for name in ('seconds','job_J','fixed_J')}for k in ('B','C')})
    data=dict(values=groups,medians=med,block_changes=pairs)
    for k,v in med.items():print(k,'%.2f s, %.2f J with recovery, %.2f J in 24s, %.1f C'%(v['seconds'],v['job_J'],v['fixed_J'],v['peak_C']))
    tmp=folder/'report.new'
    with tmp.open('x')as f:json.dump(data,f,indent=2,allow_nan=False)
    tmp.replace(folder/'report.json')
    return data
def main():
    p=argparse.ArgumentParser(description=__doc__)
    opts=p.add_mutually_exclusive_group(required=True)
    opts.add_argument('--check',action='store_true')
    opts.add_argument('--trial',action='store_true')
    opts.add_argument('--report',type=Path)
    flags=p.parse_args()
    if flags.report:
        path=flags.report.resolve(strict=True)
        need(path.parent==D/'runs'and path.name.startswith('combined-'),'local data only')
        replay(path);return
    with compare.lease(flags.trial):
        check()
        if flags.check:print('AC, stock, encoders, thermal, guard and load checks passed.');return
        print('12 encodes, stock and automatic requests up to 2,652 MHz. Ctrl+C cancels.',flush=True)
        compare.privilege()
        check()
        live=b.Live(print)
        with Session('combined')as s:
            for idx,label in enumerate(ORDER,1):
                print('Test',idx,'of',len(ORDER),'setting',MODES[label],flush=True)
                row=case(s,label,live)
                s.record(**row)
                v=row['stats']
                print('%.2fs   %.2f J   %.2f J in 24s   peak %.1f C. Output and stock verified.'%
                    (v['seconds'],v['job_J'],v['fixed_J'],v['peak_C']),flush=True)
            s.rest(.2,lambda x:x['C']<64)
            s.done()
        replay(s.folder)
        print('Complete. All videos match and the original limits are back.')
if __name__=='__main__':
    signals()
    try:main()
    except KeyboardInterrupt:sys.exit('Cancelled. '+('Stock verified.' if thermal.original() else 'Run sudo ilinux-cpu safe'))
    except (OSError,sp.SubprocessError,RuntimeError)as exc:sys.exit('Stopped. '+str(exc))
