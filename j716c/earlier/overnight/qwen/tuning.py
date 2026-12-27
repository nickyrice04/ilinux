"""Read-only verification of short, same-load experiments on the real checkpoint."""
from pathlib import Path
import sys,os,json,statistics as st
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from score import guard,records,require,digest,prompts

def validate(path):
    head,rows=records(path)
    task=head['task']
    if task not in ('submit','delta','stack','blend','projection','gates','fill','divide'):return
    schedule=[4,0,8,1,16,2,2,16,1,8,0,4] if task=='submit' else [False,True,True,False,True,False,False,True]
    if task=='fill':schedule=[0,2,1,4,8,8,4,1,2,0]
    if task=='divide':schedule=[1,2,4,4,2,1,2,4,1]
    require([r['setting'] for r in rows]==schedule,'unbalanced settings')
    ref_input=digest(prompts(128,1,248320))
    hashes=set()
    groups={}
    for index,row in enumerate(rows):
        require(row['order']==index and row['protocol']==task and row['match'] and
                [row[k] for k in ['batch','prompt_tokens','tokens_per_lane','cached_tokens']]==[1,128,18,0]
                and row['input_sha256']==ref_input and 0<row['start_C']<=62,'variant or prompt drift')
        hashes.add(row['output_sha256'])
        groups.setdefault(row['setting'],[]).append(row)
    require(len(hashes)==1,'selected IDs differ')
    rates={}
    for k,items in groups.items():
        tps=[r['decode_aggregate_tps'] for r in items]
        rates[str(k)]=dict(tps=st.median(tps),minimum=min(tps),maximum=max(tps),
                           first_ms=st.median(r['first_token_ms'] for r in items),
                           duration_ms=1000*st.median(r['end_to_end_s'] for r in items))
    output=dict(schedule=schedule,output_sha256=hashes.pop(),summary=rates)
    if task not in ('submit','divide','fill'):
        gains=[]
        for first,second in zip(rows[::2],rows[1::2]):
            a,b=sorted([first,second],key=lambda x:x['setting'])
            gains.append(100*(b['decode_aggregate_tps']/a['decode_aggregate_tps']-1))
        output['paired_tps_pct']=gains
    return output

def main():
    os.umask(0o077)
    data={}
    for p in sorted(guard.RAW.iterdir()):
        if not any('-gpu-r-'+s+'-' in p.name for s in ('submit','gates','delta','stack','blend','projection','fill','divide')):continue
        if not (p/'analysis.json').is_file():continue
        report=validate(p)
        if not report:continue
        data[p.name]=report
        print(p.name,report['output_sha256'][:10],{key:round(r['tps'],2) for key,r in report['summary'].items()},
              [round(k,2) for k in report.get('paired_tps_pct',[])])
    if data:
        dest=HERE.parent/'results/tuning.json'
        tmp=dest.with_suffix('.tmp')
        with tmp.open('x') as f:json.dump(data,f,indent=2,allow_nan=False)
        tmp.replace(dest)
if __name__=='__main__':main()
