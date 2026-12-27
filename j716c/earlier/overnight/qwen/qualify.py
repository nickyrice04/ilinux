"""Validate local Qwen4 traces, accuracy controls, interruption and paired latency."""
from pathlib import Path
from statistics import median
import sys,json,os
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from score import records,require,ROOT,guard,windows,prompts,digest,MAC
sys.path.insert(0,str(ROOT/'benchmarks/match'))
import resume,branch_report
def validate(path):
    if '-gpu-r-branches-' in path.name:
        result=branch_report.analyze(path)
        rows=windows.read(path/'branches.out')
        require(result['verified']['groups']==32 and all(
            b['started_ns']-a['ended_ns']>=23e9 for a,b in zip(rows[1:-2],rows[2:-1])),
            'timing drift')
        meter=windows.read(path/'samples.jsonl')
        rests=[]
        for group in rows[1:-2]:
            ended=group['ended_ns']/1e9
            w=windows.window(meter,ended+10,ended+22)
            require(w['samples']>=46 and w['changes']>=3 and w['actual_brightness_median']==.4
                    and w['actual_brightness_change']==0,'panel or meter during resident rest')
            rests.append(w['system_W'])
        require(len(rests)==32,'missing rest')
        result['loaded_rests_10_to_22s_W']=windows.describe(rests)
        return result
    head,rows=records(path)
    mode=head['task']
    if mode=='project':
        require(all(x['same_logits'] and x['rel']==0 and x['top'] for x in rows)
                and [x['step'] for x in rows]==list(range(8)),'projection score drift')
        return dict(exact=8*248320)
    if mode=='trace':
        require(len(rows)==48,'trace incomplete')
        times=[]
        for i in range(4):
            current=rows[i*12:i*12+12]
            for j,x in enumerate(current):
                require((x['order'],x['step'],x['route'],x['traces'])==(i,j,i in (1,2),40)
                        and x['same'] and x['top'],'replay mismatch')
            times.append(median(q['ms'] for q in current))
        return dict(exact=36*248320,median_ms=times)
    if mode=='routing':
        out=[]
        require(len(rows)==16,'route groups')
        for i,shape in enumerate(([1,39],[1,127],[4,127],[1,511])):
            group=rows[i*4:i*4+4]
            require([x['setting'] for x in group]==[0,1,1,0] and all(
                r['shape']==shape and r['same'] and r['order']==j for j,r in enumerate(group)),'scheduling drift')
            out.append(dict(shape=shape,original=median(r['ms'] for r in group if not r['setting']),
                            ordered=median(r['ms'] for r in group if r['setting'])))
        return out
    if mode in ('screen','affinity','stages'):
        require(len(rows)==dict(screen=3,affinity=10,stages=6)[mode] and len({x['output_sha256']
                for x in rows})==1,'missing or changed output')
        k='layers' if mode=='stages' else 'setting'
        require([r[k] for r in rows]==dict(screen=[0]*3,affinity=[0,1,2,2,1,0,1,0,0,1],
                stages=[1,2,4,4,2,1])[mode],'setting order')
        data={}
        for i,row in enumerate(rows):
            require(row['order']==i and row['protocol'] in (mode,'decode-stages'),'order')
            data.setdefault(row[k],[]).append(row)
        return {'output':rows[0]['output_sha256'],'median':{s:{key:median(v[key] for v in chunk)
                for key in ('first_token_ms','decode_aggregate_tps','cpu_s','total_us','submit_us','wait_us','thread_us')
                if key in chunk[0]} for s,chunk in data.items()}}
    if mode=='boundary':
        a,=rows
        meta,b=windows.read(MAC/'wideboundary.jsonl')
        require(a['steps']==b['steps']==64 and a['input_sha256']==b['input_sha256']==digest(prompts(128,1,248320)),
                'prompt drift')
        return dict(linux=a['first_difference'],mac=b['first_difference'])
    if mode=='resume':
        actual=resume.validate(rows[:-1])
        expected=rows[-1].copy()
        require(expected.pop('protocol')=='idle-gap' and json.loads(json.dumps(actual))==expected,'pause drift')
        return {k:{m:v[m]['median'] for m in ('first_ms','second_ms','delta_ms','read_bytes','gap_ms')} for k,v in actual['pauses'].items()}
    if mode=='cancel':
        require([r['cancel'] for r in rows]==list(range(6)) and all(r['restored'] and r['stop'] and r['tokens']==5
                    for r in rows),'discarded state changed answer')
        return dict(verified=6)
    if mode=='inventory':
        groups=[v for v in rows if v.get('type')=='batch']
        require([r['lanes'] for r in groups]==[1,4] and all(r['output_sha256']==branch_report.OUTPUT and
                r['verified_tokens']==20 and r['verified_stops']==4 for r in groups),'lookup mismatch')
        return {r['lanes']:(r['ended_ns']-r['started_ns'])/1e6 for r in groups}

def main():
    os.umask(0o077)
    data={}
    for p in sorted(guard.RAW.glob('*-gpu-r-*')):
        if not (p/'analysis.json').exists():continue
        if not any('-r-'+k+'-' in p.name for k in ('branches','project','trace','routing','affinity','stages',
                 'screen','boundary','resume','cancel','inventory')):continue
        data[p.name]=validate(p)
    dest=here.parent/'results/qualified.json'
    tmp=dest.with_suffix('.tmp')
    with tmp.open('x') as f:json.dump(data,f,allow_nan=False,indent=1)
    tmp.replace(dest)
    print('Verified',len(data),'specialist results')
    for k,r in data.items():
        if any(m in k for m in ('-screen-','-resume-','-inventory-','-boundary-')):print(k,r)
if __name__=='__main__':main()
