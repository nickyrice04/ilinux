"""Pair the two earlier desktop experiments with their own CPUFreq samples."""
from pathlib import Path
import statistics as st,json
here=Path(__file__).resolve().parent
def rows(f):return list(map(json.loads,f.read_text().splitlines()))
def replay(name):
    src=Path.home()/'eyelinux/build/match/raw'/name
    meter=rows(src/'samples.jsonl')
    events=rows(src/'events.jsonl')
    labels=[e for e in events if e['event']=='done']
    assert ''.join(e['name'][0]for e in labels)=='ABBABAAB'
    out={}
    for key in ['A','B']:
        obs=[q for e in labels if e['name'][0]==key for q in meter if e['start']+4<q['t']<e['end']]
        assert len(obs)>50 and all(q['ac'] and q['requested_mhz']==2100 for q in obs)
        freq=[[q[f'linux_cpu{i}_mhz'] for i in range(3)]for q in obs]
        out[key]=dict(n=len(freq),all_at_cap=sum(r==[1992,1992,1980]for r in freq),
             median_MHz=list(map(st.median,zip(*freq))),mean_W=st.mean(q['PSTR']for q in obs))
    return out
if __name__=='__main__':
    result={x:replay(x)for x in ['a2-desktop','m1-desktop']}
    print(result)
    (here/'desktop.json').write_text(json.dumps(result,indent=2)+'\n')
