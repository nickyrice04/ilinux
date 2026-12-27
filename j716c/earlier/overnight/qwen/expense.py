"""Compare end-to-end system energy inside a single loaded Qwen4 model."""
from itertools import permutations
import time

def schedule():
    return [v for order in permutations(('base','tuned','native')) for v in order]

def measure(net,mode,emit):
    from replay import cool,resources,decode,require,prompts
    require(mode=='gpu' and net.special and not net.pad_decode and not net.bundled,'need native candidate')
    candidate=(net.special,net.submit_every,net.prefill_every)
    rows=prompts(128,1,248320)
    selected=None
    for i,route in enumerate(schedule()):
        net.special,net.submit_every,net.prefill_every={
            'base':(None,4,0),'tuned':(None,1,4),'native':candidate}[route]
        net.use_delta=net.blended=route!='base'
        if net.tape_sha:net.captured=route=="native"
        # Leave six seconds of tail plus four quiet seconds between jobs.
        temp=cool(mode,10)
        began=time.monotonic()
        out,row=decode(net,rows,64,split=True)
        ended=time.monotonic()
        if selected is None:selected=out
        require(out==selected and len(out)==1 and len(out[0])==64,'greedy output changed')
        emit(protocol='work-cost',order=i,route=route,begin=began,end=ended,
             start_C=temp,end_C=resources(mode),match=True,**row)
    time.sleep(7)

def analyze(folder):
    from score import records,windows,digest,prompts,require
    from statistics import median
    header,rows=records(folder)
    samples=windows.read(folder/'samples.jsonl')
    require(header['task']=='expense' and header.get('extension_sha') and
            [r['route'] for r in rows]==schedule(),'missing crossover')
    matches=set()
    expected=digest(prompts(128,1,248320))
    # Preserve schedule order so identical replays produce identical JSON bytes.
    series={k:[] for k in dict.fromkeys(schedule())}
    last=0
    for i,r in enumerate(rows):
        matches.add(r['output_sha256'])
        a,b=r['begin'],r['end']
        require(r['protocol']=='work-cost' and r['order']==i and a-last>9.99 and 0<b-a<25
                and r['match'] and r['start_C']<=62 and r['input_sha256']==expected and
                [r[k] for k in ('batch','prompt_tokens','tokens_per_lane','cached_tokens')]==[1,128,64,0],
                'interval or task mismatch')
        last=b
        w=windows.window(samples,a,b,6)
        require(0<w['system_J']<2500 and w['peak_C']<85,'unqualified power')
        series[r['route']].append(dict(J=w['system_J'],s=b-a,start_C=r['start_C'],peak_C=w['peak_C'],
            first_ms=r['first_token_ms'],tps=r['decode_aggregate_tps']))
    require(len(matches)==1,'answers differ')
    rates={}
    for route in ('base','tuned','native'):
        values=series[route]
        rates[route]={k:median(v[k] for v in values) for k in values[0]}
        rates[route].update(low_J=min(v['J'] for v in values),high_J=max(v['J'] for v in values),
            wins_vs_base=sum(v['J']<c['J'] for v,c in zip(values,series['base'])))
    return dict(variant=header['variant'],output_sha256=matches.pop(),tail=6,schedule=schedule(),
                medians=rates,measurements=series)

if __name__=='__main__':
    from pathlib import Path
    import sys,os,json
    here=Path(__file__).resolve().parent
    sys.path.insert(0,str(here))
    from score import guard
    os.umask(0o077)
    data={}
    for p in sorted(guard.RAW.glob('*-gpu-r-expense-*')):
        if (p/'analysis.json').exists():
            rec=analyze(p)
            data[p.name]=rec
            for k,v in rec['medians'].items():
                print(p.name,k,{q:round(m,3) for q,m in v.items()})
    if not data:raise ValueError('no measurements')
    path=here.parent/'results/expense.json'
    tmp=path.with_suffix('.new')
    with tmp.open('x') as f:json.dump(data,f,allow_nan=False,indent=1)
    tmp.replace(path)
