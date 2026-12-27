"""Offline replay against raw timings, clock transitions, output hashes and temperatures."""
import json,statistics as st,sys,hashlib
from pathlib import Path
from collections import defaultdict
sys.path.insert(0,str(Path(__file__).resolve().parent))
from trial import lab, need, c, MODEL, validate_fixed, metrics, recover

def replay_qwen(rows,e):
    from gpu.measure import accepted
    job=e['job']
    accepted(job)
    a,b=job['begin'],job['end']
    horizon=e['horizon']
    need(job['event']=='decoded' and job['tokens_per_lane']==64 and job['cached_tokens']==0 and
         b>a and abs(job['end_to_end_s']-(b-a))<.1,'wrong Qwen job')
    need(horizon==(12 if (job['batch'],job['prompt_tokens'])==(1,128) else 16),'wrong horizon')
    thru=lab.window(rows,a,b+7)
    fixed=lab.window(rows,a,a+horizon)
    return dict(s=b-a,J=thru['J'],equal_J=fixed['J'],C=fixed['peak'],base_W=lab.window(rows,a-2.5,a)['W'],
                rate=job['decode_aggregate_tps'],first=job['first_token_ms'],**recover(rows,a,b))

def load(f):
    return [json.loads(l) for l in f.read_text().splitlines()]
def median(group):
    return {k:st.median(q[k] for q in group if q[k] is not None)
            for k in group[0] if k!='code' and any(q[k] is not None for q in group)}
def compute(folder):
    events=load(folder/'events.jsonl')
    rows=load(folder/'data.jsonl')
    begin,end=events[0],events[-1]
    receipt=json.loads((folder/'complete').read_text())
    need(begin['event']=='begin' and end['event']=='restored' and begin['original']==end['mode'],'missing restore')
    need(all(begin['service'][k]==receipt[k] for k in ('MainPID','NRestarts')),'restarted')
    level=begin.get('level',0)
    need(level in c.BURSTS and end.get('level',0)==level,'single-thread allowance changed')
    allowed=max([2964,level]+[q['level'] for q in events if q['event']=='light'])
    need(all(-.5<x['age']<2.8 and x['ac'] and x['panel']==rows[0]['panel']>0 and
             max(x['C'],x['temp'])<80 and x['W']>0 and max(x['high'])<=allowed for x in rows),
         'environment')
    need(not any(any(x['events'].get(k) for k in ('hard','down','sensor-lost')) for x in rows),'thermal event')
    need(all((max(*x['high'],x['request'])<=2964 or
              (max(*x['high'],x['request'])<=allowed and x['mode']=='H' and x['C']<73))
             for x in rows),'unexpected single-thread request')
    cases=[e for e in events if e['event'] in ('peak','fixed','blocks','qwen','steady','codec','arithmetic','desktop','light')]
    need(len({q['event'] for q in cases})==1,'mixed or empty trial')
    if cases[0]['event']=='qwen':
        warm,=[q for q in events if q['event']=='warm']
        need(replay_qwen(rows,warm)==warm['metrics'],'Qwen warm-up mismatch')
    if cases[0]['event']=='light':
        need(events[1]['event']=='level-initial' and events[-2]['event']=='level-restored' and
             events[1]['level']==events[-2]['level'] and max(q['C']for q in rows)<73,'light restoration')
    if cases[0]['event']=='steady':
        passes=[q['job'] for q in events if q['event']=='pass']
        need(passes==[j for e in cases for j in e['jobs']],'steady passes differ')
        if any(e['kind']=='efficient' for e in cases):
            from continuous import inputs
            need(events[1]==dict(event='encoders',inputs=inputs()) and
                 ''.join(e['code']for e in cases)=='SHHSHSSH' and
                 all(e['kind']=='efficient' and len(e['jobs'])==6 for e in cases) and
                 max(max(q['C'],q['temp'])for q in rows)<73,'changed six-encode study')
    data=[]
    groups=defaultdict(list)
    for e in cases:
        code=e['code']
        jobs=e['jobs'] if 'jobs' in e else [e['job']]
        label=code
        a,b=jobs[0]['begin'],jobs[-1]['end']
        during=[x for x in rows if a<=x['t']<=b]
        need(during and all(x['mode']==code for x in during),'wrong policy')
        if code=='S':need(all(x['high']==[1992,1992,1980] and x['request']==2100 for x in during),'stock changed')
        if e['event']=='peak':
            values=[]
            for job in jobs:
                need(job['argv']==lab.cpubench(e['threads'],e['kind']),'reference mismatch')
                lab.validate(job['argv'],job['result'])
                values.append(job['result']['aggregate_median'])
            ref=MODEL[f"{e['kind']} {e['threads']}T"]['median']
            tail=st.median(values[-3:])
            summary=dict(cold=values[0],tail=tail,first_pct=100*values[0]/ref,tail_pct=100*tail/ref,
                         C=max(x['C']for x in during),**recover(rows,a,b))
        else:
            if e['event']=='light':
                from light.measure import summarize
                label=e['case']
                need((code==label=='S' and not e['level']) or
                     (code=='H' and c.BURSTS[int(label)]==e['level']),'wrong allowance')
                summary=summarize(rows,jobs,e['level'],e['kind'],code)
            elif e['event']=='blocks':
                from blocks.measure import metrics as block_metrics, EXPECTED
                need(e['digest']==EXPECTED and e['threads']==int(e['job']['argv'][1]),'different block executable')
                summary=block_metrics(rows,e['job'],code)
                label+=str(e['threads'])
            elif e['event']=='qwen':
                summary=replay_qwen(rows,e)
            elif e['event']=='steady':
                from continuous import stats
                summary=stats(rows,jobs,code,e['kind'])
            else:
                validate_fixed(jobs[0],e['kind'],e['threads'])
                summary=metrics(rows,jobs[0],e['horizon'])
                if e['event']=='codec':label+='+'+e['kind']
                if e['event']=='arithmetic':
                    from arithmetic import check_job
                    label+='+'+e['kind']
                    check_job(e,cases[0])
                    summary.update(rate=json.loads(jobs[0]['value'])['rate'])
                if e['event']=='desktop':
                    from desktop_encode import CASES
                    label=e['label']
                    need(CASES[label]==(code,e['quiet'],e['kind']) and e['restored'] and
                         e['screen']==cases[0]['screen'] and e['horizon']==24,'desktop condition changed')
            for k,v in e['metrics'].items():
                need(v==summary[k] or (k=='restored_s' and v is None),'different integration '+k)
            need(summary['restored_s'] is not None,'recovery not seen')
        data.append(dict(code=label,**summary))
        groups[label].append(summary)
    totals={code:median(group) for code,group in groups.items()}
    diffs={}
    reference=next((k for k in ('S','S1','S+encode','S+work','T','B','0') if k in totals),None)
    keys=['cold','tail','s','J','equal_J','heat_J','rate','first','fps']
    for code, values in totals.items():
        if code==reference or reference is None: continue
        base=totals[reference]
        diffs[code]={k:100*(values[k]/base[k]-1) for k in keys if k in values}
    sep=',' if any(len(k)>1 for k in totals) else ''
    result=dict(order=sep.join(q['code']for q in data),metrics=totals,pct_change=diffs,
                initial_single_mhz=level,
                panel=rows[0]['panel'],service_pct_one_core=(int(receipt['CPUUsageNSec'])-
                int(begin['service']['CPUUsageNSec']))*1e-7/(end['t']-begin['t']),
                peak_C=max(x['C'] for x in rows),cases=data,
                sources={n:hashlib.sha256((folder/n).read_bytes()).hexdigest()
                         for n in ('events.jsonl','data.jsonl','complete')})
    if any('observed_stock' in x or x.get('state') in ('guard hold','telemetry unavailable') for x in rows):
        import decline
        result['reductions']=decline.review(rows,level)
    return result
if __name__=='__main__':
    for arg in sys.argv[1:]:
        folder=Path(arg)
        result=compute(folder)
        (folder/'report.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
        print(folder.name,result['order'],'peak C',result['peak_C'],'service %',round(result['service_pct_one_core'],3))
        for k,v in result['metrics'].items():print(c.NAMES.get(k,k),*(f'{n}={val:.3f}'for n,val in v.items()))

