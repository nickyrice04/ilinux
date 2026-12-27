"""Re-read accepted Linux trials and compare protocols before reporting timings."""
from pathlib import Path
import hashlib,json,sys,statistics as st,math
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent),str(HERE.parents[1]/'qwen')]
from verified import ROOT,REV,Q,require
import guard
import windows
sys.path[:0]=[str(Q.parent/'quality'),str(Q.parent)]
import quality
from engine import prompts,digest
MAC=ROOT/'benchmarks/results/macos-2026-12-11-eyelinux/qwen4'
def reference(name):
    head,*data=windows.read(MAC/(name+'.jsonl'))
    require(head.get('revision')==REV and head.get('backend')=='metal' and
            head.get('mtp') is False and head.get('pad_decode') is True,'Mac model metadata')
    return data
def records(root):
    events=windows.read(root/'events.jsonl')
    require(events[-1].get('event')=='close' and events[-1]['reason'] is None,'rejected run')
    jobs=windows.report(root)
    manifest=json.loads((root/'analysis.json').read_bytes())
    require(list(jobs)==['check'] and jobs==manifest['jobs'],'meter changed')
    samples=windows.read(root/'samples.jsonl')
    require(all(r['ac']==1 and r['actual_brightness']==.4 and r['TCMb']<85 for r in samples),
            'temperature or display outside cohort')
    header,*rows,done=windows.read(root/'check.out')
    require(header['bench']=='qwen4-linux' and header['revision']==REV and done['done'],'model or completion')
    return header,rows
def groups(rows):
    data={}
    for r in rows:
        if r.get('protocol') not in ('split-last','split-text'):continue
        key=tuple(r[k] for k in ('protocol','prompt_tokens','batch','tokens_per_lane','cached_tokens'))
        data.setdefault(key,[]).append(r)
    return data
def summarize(values):
    return {x:st.median(r[x] for r in values) for x in
            ['first_token_ms','first_text_ms','complete_answer_ms','decode_aggregate_tps','end_to_end_s']
            if all(type(r.get(x)) in (float,int) and r[x]>0 for r in values)}
def timings(rows):
    ref=groups(reference('wide')+reference('widetext'))
    ref.update({k:v for k,v in groups(reference('widelong')).items() if k[1]==1536})
    data=[]
    output={}
    for k,values in groups(rows).items():
        if k not in ref:continue
        other=ref[k]
        protocol,n,b,count,cached=k
        require(len(values)==len(other) and cached in (0,n-1) and
                [r['rep'] for r in values]==[r['rep'] for r in other],'missing repetitions')
        require(len(set(r['input_sha256'] for r in values+other))==1,'input mismatch')
        if protocol=='split-text':
            require(all(r['stopped'] and r['complete_answer_ms']>0 for r in values+other),'answer stop')
        else:require(values[0]['input_sha256']==digest(prompts(n,b,248320)),'wrong input sequence')
        for r in values:
            require(output.setdefault(k[:-1],r['output_sha256'])==r['output_sha256'],'unstable Linux response')
        same=all(r['output_sha256']==other[0]['output_sha256'] for r in values)
        require(all(r['match_mac']==same for r in values),'digest claim')
        data.append(dict(protocol=protocol,prompt=n,batch=b,output=count,cached=cached,
                         n=len(values),exact=same,linux=summarize(values),mac=summarize(other)))
    return data
def checks(items):
    trial,=[r for r in items if r.get('bench')=='qwen4-quality']
    ref,=reference('widequality')
    task=hashlib.sha256(Path(quality.__file__).read_bytes()).hexdigest()
    require(task==trial['task_source']==ref['task_source'],'quality source')
    rows=trial['rows']
    require(set(rows)==set(ref['rows'])==set(quality.CASES) and len(rows)==20 and
            quality.totals(rows)==trial['scores'],'score count')
    require(all(r['input_sha256']==ref['rows'][k]['input_sha256'] for k,r in rows.items()),'quality encoding')
    matches=sum(r['output_sha256']==ref['rows'][k]['output_sha256'] for k,r in rows.items())
    require(matches==trial['matched'],'quality digest count')
    stops={r['case']:r['stop'] for r in items if 'case' in r}
    require(set(stops)==set(rows),'missing stop records')
    return dict(correct=trial['scores']['correct'],mac=ref['scores']['correct'],same_text=matches,
                stop_count=sum(stops.values()),changed_scores=[k for k,v in rows.items()
                  if v['pass']!=ref['rows'][k]['pass']])
def power(rows):
    r,=[d for d in rows if d.get('protocol')=='whole-energy']
    ref=reference('widereverse')[0]
    cost=r['total_W']*r['seconds']/r['output_tokens']
    require(math.isclose(cost,r['J_per_output_token'],rel_tol=.0003) and
            r['input_sha256']==ref['input_sha256'] and r['prompt_tokens']==128
            and r['seconds']>=15 and r['output_tokens']%r['tokens_per_lane']==0,'energy protocol')
    return dict(seconds=r['seconds'],tokens=r['output_tokens'],J=r['J_per_output_token'],watts=r['total_W'],
                exact=r['output_sha256']==ref['output_sha256'],
                pauses=r.get('pauses',[]),matched_length=r['tokens_per_lane']==128 and r['seconds']>=30)
def analyze(path):
    header,rows=records(path)
    info={'load_s':header['load_s'],'variant':header['variant'],'device':header['device']}
    task=header['task']
    if task=='quality':info.update(quality=checks(rows))
    elif task in ('energy','power','burst','paced'):info.update(cost=power(rows))
    elif task in ('all','one','text','doc','four','long'):info.update(timings=timings(rows))
    else:return None
    return info
def main():
    data={}
    for path in sorted(guard.RAW.iterdir()):
        if '-gpu-r-branches-' in path.name:continue
        if '-gpu-r-' not in path.name or not (path/'analysis.json').exists():continue
        record=analyze(path)
        if record:data[path.name]=record
    if not data:raise ValueError('no completed reference-length trials')
    target=HERE.parent/'results/qwen.json'
    json_text=json.dumps(data,allow_nan=False,indent=1)+'\n'
    tmp=target.with_suffix('.tmp')
    with tmp.open('x') as f:f.write(json_text)
    tmp.replace(target)
    for k,v in data.items():
        print(k,round(v['load_s'],3),'s',v.get('quality') or v.get('cost') or
              [(r['batch'],r['prompt'],r['cached'],r['exact'],r['linux']['first_token_ms'],
               r['linux'].get('decode_aggregate_tps')) for r in v['timings']])
if __name__=='__main__':
    import os
    os.umask(0o077)
    main()
