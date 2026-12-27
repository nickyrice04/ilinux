"""Verify the two separate desktop comparisons against the recorded meter windows."""
from pathlib import Path
from statistics import median
import sys,json,os
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from experiments import g,need,windows,RAW,ORDER

def replay(label):
    d=RAW/(label+'-desktop')
    data=json.loads((d/'analysis.json').read_text())
    rows=data['rows']
    expected=windows.report(d)
    need([r['name'] for r in rows]==list(expected)==[f'{k}-{i}' for i,k in enumerate(ORDER,1)],'alternation')
    samples=windows.read(d/'samples.jsonl')
    need(len(samples)==data['conditions']['samples'] and all(
        x['ac']==1 and x['actual_brightness']==.4 and x['brightness']==.4 for x in samples),'panel or power changed')
    need('Original assistant geometry and focus verified.' in (g.LOG/(d.name+'.log')).read_text(),'restore')
    for r in rows:
        need(all(r[k]==v for k,v in expected[r['name']].items()) and 24.9<=r['seconds']<=25.1 and
             r['tail_s']==0,'different meter record')
    result={}
    for key in 'AB':
        subset=[r for r in rows if r['name'][0]==key]
        ref=data['medians'][key]
        need({k:median(v[k] for v in subset) for k in ref}==ref,'median')
        result[key]=dict(system_W=ref['system_W'],app_core_percent=ref['assistant_percent'],
                         compositor_core_percent=ref['compositor_percent'],windows_W=[v['system_W'] for v in subset])
    savings=[]
    for i in range(0,len(rows),2):
        a,b=sorted(rows[i:i+2],key=lambda r:r['name'])
        need(a['name'][0]=='A' and b['name'][0]=='B','pair')
        savings.append(a['system_W']-b['system_W'])
    result.update(paired_W=savings,median_paired_W=median(savings),
                  percent_change_of_medians=100*(result['B']['system_W']/result['A']['system_W']-1))
    return result
if __name__=='__main__':
    os.umask(0o077)
    report={k:replay(k) for k in ('a2','m1')}
    tmp=here/'results/desktop.tmp'
    with tmp.open('x') as f:json.dump(report,f,indent=2,allow_nan=False)
    tmp.replace(tmp.with_suffix('.json'))
    for k,r in report.items():
        print(k,round(r['percent_change_of_medians'],1),[round(d,2) for d in r['paired_W']],
              'median paired W',round(r['median_paired_W'],2))
