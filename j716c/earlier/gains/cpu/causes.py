"""Attribute the Linux score with per-command counter identities, then compare Mac aggregates.

No inferred frequency is a macOS reading. All GHz values are observed user cycles
per on-CPU nanosecond on Linux, or explicitly labeled arithmetic projections.
"""
from pathlib import Path
import statistics as st,sys,math,json
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import benchkit as b
from benchkit import need
from cpu import probe,scheduler
MAC=b.lab.READOUT
DAILY=b.AD/'runs/daily-short.report.json'
SELECT={'original':'pmu-control-xihlcn5s','short':'pmu-modes-soy5h4ax','long':'pmu-long-2_y4uk15',
        'clusters':'scheduler-clusters-8ki27vo7','placement':'scheduler-all-685vruy1'}
PINS={MAC:'90191f48e10e4bb0ad379b6264be782d6e953cd572a5de496fa5333c68143119',
      DAILY:'635cd8eff38e8d3d04509251f48d31ad2ba35c754e14e717f00d396dd41f2808'}
def describe(seq):
    return {k:st.median(v[k]for v in seq)for k in seq[0]}
def project(row,threads,reference):
    ghz=row['mean_GHz']
    full=threads*row['ops_cycle']*ghz
    rate=full*row['active_share']
    need(abs(rate-row['speed'])<.001,'identity')
    return dict(speed=rate,mean_user_GHz=ghz,ops_per_user_cycle=row['ops_cycle'],on_cpu=row['active_share'],
                last_on_cpu=row['slow_running_share'],migrations=row['migrations'],
                vs_mac=100*rate/reference,at_full_occupancy=full,full_pct_mac=100*full/reference,
                hypothetical_GHz_same_occupancy=reference*ghz/rate,
                hypothetical_GHz_full_occupancy=reference*ghz/full)
def report():
    need(all(b.sha(k)==v for k,v in PINS.items()),'reference')
    mac=b.read(MAC)['metrics']
    daily=b.read(DAILY)
    need(daily['timing']=='short'and daily['single_mhz']==3696,'daily')
    for x in daily['sources'].values():
        need(b.sha(b.AD/'runs'/x['run']/'report.json')==x['report_sha256'],'prior series')
    summary={};stats={}
    for k,v in SELECT.items():
        folder=b.RUNS/v
        check=probe if v.startswith('pmu-')else scheduler
        summary[k]=check.report(folder)['cases']
        _,events,trace,_=b.load(folder)
        if k not in ('long','short','original'):continue
        for event in events:
            code,key,nt,measured,duration=event['spec']
            if not measured:continue
            desc=f'{key} {nt}T'
            m=mac.get(desc)
            if not m:continue
            y=project(event['row'],nt,m['median'])
            stats.setdefault(f'{k} {code} {desc}',[]).append(y)
    ncorrect=sum(len(s)for s in stats.values())
    ratios={}
    for nt in (1,18):
        for when in ('short','late'):
            key=f'{nt} thread'+('s'if nt>1 else '')+' · '+when
            entries=[q for q in daily['fma']if q[0]==key]
            need(len(entries)==2 and all(x[4]==mac[f'fma {nt}T']['median']for x in entries),'daily aggregate')
            ratios[key]={q[1]:{'linux':q[3],'mac':q[4],'pct':100*q[2]}for q in entries}
    affinity={}
    for key in ('fma','intmix','freq','fma_asm'):
        p=summary['placement']
        normal=p[key+' 18T auto']
        affinity[key]={}
        for mode in ('auto','wide','754'):
            q=p[key+' 18T '+mode]
            affinity[key][mode]=dict(speed=q['speed'],pct_delta=100*(q['speed']/normal['speed']-1),
                 migrations=q['migrations'],on_cpu=q['active_share'],ops_cycle=q['ops_cycle'],GHz=q['mean_GHz'])
    s=summary['short']
    series={}
    for key in ('fma 18T','intmix 18T','freq 18T','fma_asm 18T'):
        a,z=(s[code+' '+key]for code in ('S','H'))
        series[key]={q:100*(z[q]/a[q]-1)for q in ('speed','mean_GHz','ops_cycle','active_share')}
    return dict(inputs={**{k.name:v for k,v in PINS.items()},**SELECT},daily=ratios,checked=ncorrect,
                by_test={k:dict(n=len(v),**describe(v))for k,v in stats.items()},placement=affinity,
                profiles_pct=series,clusters=summary['clusters'],
                long=summary['long'],control=summary['original'])
if __name__=='__main__':
    data=report()
    b.write(b.RUNS/'attribution.json',data)
    for key in ('short S fma 18T','short H fma 18T','long H fma 18T','long F fma 18T'):
        print(key,' '.join(f'{k}={v:.4g}'for k,v in data['by_test'][key].items()))

