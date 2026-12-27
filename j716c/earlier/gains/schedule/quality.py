"""Pooled per-tick latency in the overlap with fixed CPU work, and paired run differences."""
from pathlib import Path
import sys,json,math,statistics as st,collections,argparse
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent.parent))
from gains import compare
from gains.compare import b,need
def quantile(x,p):return sorted(x)[math.ceil(len(x)*p)-1]
def assess(key):
    folder=compare.path(key)
    need(folder.name.split('-')[0]in ('desktop','reply'),'not a Wayland run')
    p,jobs,trace,meta=b.load(folder)
    d=b.read(folder/'report.json')
    need(d['receipt']==meta and p['order']==d['order'] and p['base']==d['base'],'wrong report')
    pairs=compare.paired(d)
    data=collections.defaultdict(list)
    misses=collections.Counter()
    for j,s in zip(jobs,d['cases'],strict=True):
        name=j['label']
        need(j['stats']==s['stats']and name==s['label']and j['i']==s['i'],'correspondence')
        result=json.loads(j['job']['value'])
        h=result['header']
        hz,start=h['hz'],h['start']
        a,z=(int(result['job'][k]*1e9)for k in ('t0','t1'))
        late=skips=0
        responses=[]
        for i,(wake,finish)in enumerate(result['replies']['times']):
            trigger,end=i*10**9//hz,(i+1)*10**9//hz
            if not a<=start+trigger<start+end<=z:continue
            if wake==finish==0:
                skips+=1
                continue
            late+=finish>end
            need(trigger<=wake<finish,'timeline')
            responses.append(((finish-trigger)/1e6,(wake-trigger)/1e6,(finish-wake)/1e6))
        need(len(responses)+skips==s['stats']['opportunities'] and
             skips+late==s['stats']['under_load_missed']and
             quantile([r[0]for r in responses],.99)==s['stats']['p99_ms'],'per-launch percentiles')
        data[name].extend(responses)
        misses[name]+=skips
    rows={}
    for name,x in data.items():
        denominator=len(x)+misses[name]
        pooled={}
        for kind,v in zip(('total','wake','roundtrip'),zip(*x)):
            pooled[kind]={str(p):quantile(v,p) for p in (.5,.95,.99,.999,1)}
        row=dict(slots=denominator,skips=misses[name],miss=sum(j['stats']['under_load_missed']for j in jobs
               if j['label']==name),over1=sum(r[0]>1 for r in x),over4=sum(r[0]>4 for r in x),
               wake_dominant_over1=sum(r[0]>1 and r[1]>r[2]for r in x),
               pooled=pooled,launch_p99=d['medians'][name]['p99_ms'])
        if name!=p['base']:
            row['paired']={k:pairs['differences'][name][k]for k in (
                'p99_ms','service99_ms','wake99_ms','over1_pct','bg_s','equal_J','J')}
        rows[name]=row
    return dict(test=folder.name,receipt=meta,n=len(p['order']),hz=p['hz'],rows=rows)
if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('tests',nargs='+')
    cli.add_argument('--save',action='store_true')
    opt=cli.parse_args()
    result={key:assess(key)for key in opt.tests}
    print('test condition slots misses over1 over4 wake_dominant p99-median p99 p99.9')
    for key,v in result.items():
        for name,r in v['rows'].items():
            print(key,name,r['slots'],r['miss'],r['over1'],r['over4'],r['wake_dominant_over1'],
              round(r['launch_p99'],3),*(round(r['pooled']['total'][s],3)for s in ('0.99','0.999')))
    if opt.save:b.write(b.RUNS/'desktop.json',result)
