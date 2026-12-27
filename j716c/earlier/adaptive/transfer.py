"""Does spreading six memory readers also help mixed or compute-heavy code?

Use only a local, generated (untrained) 1B GGUF and the known integer block.
No global scheduler or inference client settings change.
"""
import argparse, collections, hashlib, json, math, os, statistics as st, sys, time
from pathlib import Path

DIR = Path(__file__).resolve().parent
sys.path.insert(0,str(DIR))
import bandwidth
from blocks import measure as blocks
from trial import capture, line, metrics, need, sha

ROOT = Path.home()/'eyelinux/build/local-llama-v10'
BIN = ROOT/'out/bin/llama-bench'
FIXTURE = ROOT/'fixture.gguf'
MANIFEST = ROOT/'artifacts.sha256'
MANIFEST_PIN = 'b2d102e7ce8718315e47f12a2ce0baadd68de03eea78205c72d9a18f76ac5a83'
MASK = ','.join(map(str,bandwidth.CORES[:6]))
# Lower case is a negative control. Uppercase letters measure the CPU
# generation path. The external mask is inherited by the new process.
KINDS = {'H':('H',False),'P':('H',True),'S':('S',False),'Q':('S',True)}
def plan(order):
    need(0<len(order)<=36 and all(k.upper() in KINDS for k in order),'invalid conditions')
    return {'order':order,'manifest':MANIFEST_PIN,'taskset':bandwidth.AFF_PIN,'pool':blocks.EXPECTED,
            'mask':MASK,'threads':6,'gen':128,'repetitions':2}
def check():
    need(sha(MANIFEST)==MANIFEST_PIN and sha(bandwidth.AFF)==bandwidth.AFF_PIN and
         sha(blocks.BINARY)==blocks.EXPECTED,'tool drift')
    records=MANIFEST.read_text().splitlines()
    need(len(records)==9,'incomplete manifest')
    for entry in records:
        digest,name=entry.split()
        with (ROOT/name).open('rb') as src:
            need(hashlib.file_digest(src,'sha256').hexdigest()==digest,'different fixture or library')
    need(FIXTURE.stat().st_size==914081088,'fixture length changed')
def command(tag):
    _,restrict=KINDS[tag.upper()]
    prefix=[bandwidth.AFF,'-c',MASK] if restrict else []
    if tag.islower():
        return prefix+[str(blocks.BINARY),'6']
    return prefix+[str(BIN),'-m',str(FIXTURE),'-t','6','-p','0','-n','128','-r','2',
                   '-ngl','0','-dev','none','-nopo','1','-nkvo','1','-o','jsonl']
def validate(job,tag):
    need(job['argv']==command(tag),'wrong task or mask')
    if tag.islower():
        row=blocks.validate(dict(job,argv=job['argv'][-2:]))
        return 131072e9/row['milestones_ns'][-1]
    row=json.loads(job['value'])
    ns=row['samples_ns']
    need(row['n_gen']==128 and row['n_prompt']==row['n_depth']==row['n_gpu_layers']==0 and
         row['n_threads']==6 and row['devices']=='none' and row['no_op_offload']==1 and
         row['no_kv_offload'] and row['build_number']==10280 and
         Path(row['model_filename']).name=='fixture.gguf' and
         row['n_batch']==2048 and row['n_ubatch']==512,'different decoder settings')
    need(len(ns)==2 and min(ns)>0 and sum(ns)<1e9*(job['end']-job['begin']) and
         math.isclose(st.mean(128e9/t for t in ns),row['avg_ts'],abs_tol=1e-5),'timing mismatch')
    return row['avg_ts']
def score(trace,e):
    j,tag=e['job'],e['tag']
    code=KINDS[tag.upper()][0]
    a,b=j['begin'],j['end']
    d=[x for x in trace if a<=x['t']<=b]
    need(d and e['code']==code and all(x['mode']==code for x in d),'wrong CPU policy')
    if code=='S':
        need(all(x['high']==[1992,1992,1980] and x['request']==x['applied']==2100 for x in d),'stock drift')
    horizon=15 if tag.islower() else 22
    result=metrics(trace,j,horizon)
    need(b-a<horizon-7 and result['restored_s'] is not None,'incomplete recovery')
    result.update(rate=validate(j,tag))
    result.update({'cluster'+str(6*i):st.mean(q['groups'][i] for q in d)for i in range(3)})
    return result
def run(order):
    p=plan(order)
    check()
    env={'PATH':'/usr/bin','LC_ALL':'C','HOME':str(Path.home())}
    with capture('transfer') as r:
        r.limit=74
        folder=r.folder
        line(r.log,event='plan',**p)
        for tag in order:
            mode=KINDS[tag.upper()][0]
            r.settle(mode,4,56)
            need(os.sched_getaffinity(0)==set(range(18)),'inherited CPU restriction')
            idx=max(0,len(r.obs)-45)
            horizon=15 if tag.islower() else 22
            job=r.run(command(tag),horizon-7,env=env)
            r.wait(job['begin']+horizon+.25-time.monotonic(),lambda v:v['request']==v['applied']==2100)
            e=dict(event='transfer',code=mode,tag=tag,job=job)
            line(r.log,event='input',tag=tag,raw=job['value'])
            obs=score(r.obs[idx:],e)
            line(r.log,**e,metrics=obs)
            print(tag,*(f'{k}={obs[k]:.2f}'for k in ['rate','s','J','equal_J','C']),flush=True)
    check()
    report(folder)
def report(folder):
    first,p,*items,last=map(json.loads,(folder/'events.jsonl').read_bytes().splitlines())
    receipt=json.loads((folder/'complete').read_bytes())
    trace=list(map(json.loads,(folder/'data.jsonl').read_bytes().splitlines()))
    need(first['event']=='begin' and p==dict(event='plan',**plan(p['order'])) and
         last['event']=='restored' and last['mode']==first['original'] and last['level']==first['level'] and
         all(first['service'][k]==receipt[k] for k in ('NRestarts','MainPID')),'control or service changed')
    need(all(t['ac'] and t['panel']==trace[0]['panel']>0 and max(t['C'],t['temp'])<74 and
             not any(t['events'].get(k)for k in ('hard','down','sensor-lost'))for t in trace),'environment')
    groups=collections.defaultdict(list)
    cases=[]
    inputs=[i for i in items if i['event']=='input']
    for tag,i,e in zip(p['order'],inputs,(q for q in items if q['event']=='transfer'),strict=True):
        result=score(trace,e)
        need(tag==i['tag']==e['tag'] and i['raw']==e['job']['value'] and result==e['metrics'],'replay mismatch')
        groups[tag].append(result)
        cases.append(dict(tag=tag,**result))
    med={tag:{k:st.median(y[k]for y in g if y[k]is not None)for k in g[0] if
              any(y[k] is not None for y in g)}for tag,g in groups.items()}
    out=dict(plan=p,metrics=med,cases=cases,peak_C=max(t['C']for t in trace),
             sources={n:sha(folder/n)for n in ('events.jsonl','complete','data.jsonl')})
    (folder/'report.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('order',nargs='?',default='HPphPHhphpPHphHP')
    ap.add_argument('--report',type=Path)
    opt=ap.parse_args()
    if opt.report:report(opt.report)
    else:run(opt.order)
