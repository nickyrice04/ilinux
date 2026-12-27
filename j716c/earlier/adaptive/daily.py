"""Collect results for the *same* daily settings after offline replay.
The inputs are run folder names under adaptive/runs, never rerun instructions.
"""
import json, os, sys, statistics as st
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from trial import need,sha,MODEL
import control as c

KEYS=('one','many','memory','repeat1','repeat18','work1','work18','oneencode','sixencodes','confidence')
def compile_results(names,audit=None):
    need(set(names)==set(KEYS),'missing daily measurements')
    timings=set()
    levels=set()
    measurements={}
    records={}
    for label in KEYS:
        item=names[label]
        path=D/'runs'/item
        need(path.is_dir() and path.name==item and not path.is_symlink(),'unexpected directory')
        digest=sha(path/'report.json')
        if audit is not None:need(audit[item]['summary_sha256']==digest,'audit failed')
        result=json.loads((path/'report.json').read_bytes())
        hashes=result.get('hashes',result.get('sources'))
        need(hashes and set(hashes)=={'complete','data.jsonl','events.jsonl'} and
              all(sha(path/k)==h for k,h in hashes.items()),'modified measurements')
        first,*details,last=map(json.loads,(path/'events.jsonl').read_bytes().splitlines())
        need(first['event']=='begin' and first['original']==last['mode']=='adaptive' and first['wake']=='1'
             and first['level']==last['level'] and last['event']=='restored','unconfirmed control')
        timings.add(first.get('timing','standard'))
        levels.add(first['level'])
        records[label]=dict(run=item,report_sha256=digest)
        measurements[label]=result
    need(len(timings)==len(levels)==1 and levels<={3240,3696} and timings<=set(c.TIMINGS),
         'mix of control settings')
    table={}
    for label in ('one','many','memory'):
        report=measurements[label]
        need(report['plan']['kind']==label and report['plan']['rounds']==(3 if label=='memory' else 5)
             and report['plan']['pair']=='SH' and report['level'] in levels,'control schedule')
        for name,result in report['metrics'].items():
            need(name not in table and all(len(job)==report['plan']['rounds']for job in result['observations'].values()),
                 'repeated or missing results')
            table[name]={k:result[k] for k in ('medians','mac','speed_pct_mac','unit','lower_is_better')}
    series=[]
    distribution={}
    extra=measurements['confidence']
    need(extra['plan']['kind']=='fma' and extra['plan']['rounds']==15 and
         extra['plan']['pair']=='SH' and extra['level'] in levels,'extra pairs')
    for count in (18,1):
        repeated=measurements['repeat'+str(count)]
        name='fma '+str(count)+'T'
        lead=table[name]
        mac=MODEL[name]['median']
        need(lead['mac']==mac and repeated['order']=='SHHSHSSH','FMA reference')
        original=measurements['one' if count==1 else 'many']['metrics'][name]
        plus=extra['metrics'][name]
        need(plus['mac']==mac,'Mac result changed')
        dist=distribution[name]={}
        for code in 'SH':
            values=original['observations'][code]+plus['observations'][code]
            need(len(values)==20 and all(v>0 for v in values),'expected 20 measured jobs')
            q1,med,q3=st.quantiles(values,n=4,method='inclusive')
            dist[code]=dict(n=len(values),median=med,pct_mac=100*med/mac,q1=q1,q3=q3,
                            low=min(values),high=max(values),first5=original['medians'][code],
                            next15=plus['medians'][code])
        a=original['observations']['S']+plus['observations']['S']
        b=original['observations']['H']+plus['observations']['H']
        dist['adaptive_wins']=sum(y>x for x,y in zip(a,b,strict=True))
        raw=list(map(json.loads,(D/'runs'/names['repeat'+str(count)]/'events.jsonl').read_bytes().splitlines()))
        peaks=[e for e in raw if e['event']=='peak']
        need(len(peaks)==8 and all(e['kind']=='fma' and e['threads']==count and len(e['jobs'])==7 for e in peaks),
             'wrong CPU reference')
        for phase in ('short','late'):
            for code,mode in (('S','Stock'),('H','Adaptive')):
                actual=dist[code]['median'] if phase=='short' else repeated['metrics'][code]['tail']
                series.append([f'{count} thread'+('s' if count>1 else '')+' · '+phase,mode,actual/mac,actual,mac])
    energy={}
    for key,what,period,n,task in [('work1','1 thread',17,1,'work'),('work18','18 threads',17,18,'work'),
                                   ('oneencode','1 encode',24,18,'encode'),('sixencodes','6 encodes',109,18,'encode')]:
        report=measurements[key]
        raw=list(map(json.loads,(D/'runs'/names[key]/'events.jsonl').read_bytes().splitlines()))
        if key=='sixencodes':
            ev=[e for e in raw if e['event']=='steady']
            need(report['order']=='SHHS' and len(ev)==4 and all(
                len(e['jobs'])==6 and e['kind']==task for e in ev),'wrong repeated application')
        else:
            ev=[e for e in raw if e['event']=='fixed']
            need(report['order']=='SHHSHSSH' and len(ev)==8 and all(e['kind']==task and
                 e['threads']==n and e['horizon']==period for e in ev),'wrong fixed work')
        pairs=[]
        for i in range(0,len(ev),2):
            y={p['code']:p['metrics']for p in ev[i:i+2]}
            pairs.append({k:y['H'][k]/y['S'][k]-1 for k in ('s','J','equal_J')})
        x=report['metrics']
        energy[what]=dict(period=period,comparisons=pairs,
                          stock={k:x['S'][k]for k in ('s','J','equal_J')},
                          adaptive={k:x['H'][k]for k in ('s','J','equal_J')},
                          change={k:x['H'][k]/x['S'][k]-1 for k in ('s','J','equal_J')})
    return dict(timing=timings.pop(),single_mhz=levels.pop(),sources=records,metrics=table,fma=series,
                fixed=energy,distribution=distribution,peak_C=max(m['peak_C']for m in measurements.values()))
if __name__=='__main__':
    os.umask(0o077)
    if len(sys.argv)!=2:raise SystemExit('Provide a daily JSON input map under adaptive/runs.')
    f=Path(sys.argv[1])
    need(f.resolve().parent==D/'runs' and f.name.startswith('daily-') and f.suffix=='.json' and f.is_file(),
         'use a local daily measurement map')
    records=json.loads((D/'runs/audit.json').read_bytes())['verified']
    out=compile_results(json.loads(f.read_bytes()),records)
    dest=f.with_suffix('.report.json')
    dest.write_text(json.dumps(out,allow_nan=False,indent=2)+'\n')
    print(dest)
