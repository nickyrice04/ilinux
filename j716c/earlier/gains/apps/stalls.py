"""Pool fixed-length generated steps across repeats of the same condition. No model or prompt files."""
from pathlib import Path
import sys,math,statistics as st,json,collections,argparse
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent.parent))
from gains import compare
from gains.compare import b,need
def parse(key):
    folder=compare.path(key)
    p,items,trace,proof=b.load(folder)
    rep=b.read(folder/'report.json')
    tag=folder.name.split('-')[0]
    need(proof==rep['receipt'] and tag in ('decode','latency','binding','workers')
         and not p.get('fixed') and len({b.compact(i['stats']['check'])for i in items})==1,'unsupported')
    groups=collections.defaultdict(list)
    for item in items:
        lines=item['job']['value'].splitlines()
        if tag=='workers':
            need(len(lines)==2 and json.loads(lines[0])==item['stats']['module'],'module witness')
        else:
            need(len(lines)==1,'unexpected decoder diagnostic')
        data=json.loads(lines[-1])
        times=data['tokens']
        need(len(times)==p['args'][1]*p['args'][2] and min(times)>0 and
             item['stats']['rate']==len(times)*1e9/sum(times),'timing')
        groups[item['label']].extend(times)
    out={}
    for name,v in groups.items():
        need(len(v)==p['args'][1]*p['args'][2]*len(p['order']),'counts')
        slow=[n for n in v if n>20_000_000]
        out[name]=dict(count=len(v),over20=len(slow),total_ns=sum(v),slow_ns=sum(slow),
            slow_pct=sum(slow)*100/sum(v),p50=st.median(v)/1e6,p99=sorted(v)[math.ceil(.99*len(v))-1]/1e6)
    return dict(folder=folder.name,receipt=proof,by_worker=out)
if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('runs',nargs='+')
    cli.add_argument('--save',action='store_true')
    opt=cli.parse_args()
    checks={k:parse(k) for k in opt.runs}
    print('series | workers | decode steps | steps over 20 ms | share of time | median ms | p99 ms')
    for key,g in checks.items():
        for name,z in g['by_worker'].items():
            print(key,name,z['count'],z['over20'],*(f"{z[q]:.2f}"for q in ('slow_pct','p50','p99')))
    if opt.save:b.write(b.RUNS/'delays.json',checks)
