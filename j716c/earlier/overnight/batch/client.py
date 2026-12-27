"""Compare exact, already-available inputs including fresh model loads and exit."""
from pathlib import Path
import hashlib,json,os,statistics as st,subprocess as sp,sys,time

HERE=Path(__file__).resolve().parent
if __name__=='__main__':
    from resource import setrlimit,RLIMIT_CORE
    setrlimit(RLIMIT_CORE,(0,0))
    mode,exe,model,count=sys.argv[1:]
    sys.path.insert(0,str(Path(exe).parent))
    import local
    payload=local.synthetic()
    expected=None
    records=[]
    assert mode in ('reuse','batch')
    for _ in range(int(count)):
        start=time.monotonic()
        p=sp.run([exe,model,'--max-tokens','5','--'+mode],input=payload,stdout=sp.PIPE,check=True,timeout=35)
        ms=1000*(time.monotonic()-start)
        rows=list(map(json.loads,p.stdout.splitlines()))
        assert len(rows)==4 and [x['reused_tokens'] for x in rows]==[0,1050,1050,1050]
        assert all(x['input_tokens']==1079 and len(x['tokens'])==5 and not x['mismatch'] and not x['compared']
                   and (mode=='reuse' or x['strategy']=='four') for x in rows)
        result=[(x['tokens'],x['eog']) for x in rows]
        if expected is None:expected=result
        assert result==expected
        records.append(ms)
    print(json.dumps(dict(mode=mode,durations=records,selected=20*int(count),
                         output=hashlib.sha256(json.dumps(expected).encode()).hexdigest())))
    raise SystemExit
sys.path.insert(0,str(HERE.parent))
from experiments import ORDER,LOG,windows,linux,need,digest

def compare(s):
    exe=LOG/'batch/complete'
    model=linux.fixture_path()
    env={k:v for k,v in os.environ.items() if not k.startswith(('LD_','LLAMA_','GGML_','MATCH_','MESA_'))}
    env['XDG_CACHE_HOME']=str(exe.parent/'cache')
    s.mark('input',executable=digest(exe),mode='process-reload')
    controls={'A':'reuse','B':'batch'}
    results={'reuse':[],'batch':[]}
    expected=None
    jobs={}
    for i,key in enumerate('AB'+ORDER):
        warm=i<2
        n=1 if warm else 5
        name=('init' if warm else 'run')+'-'+key+'-'+str(i)
        s.cool(threshold=62,minimum=8)
        s.job(name,[sys.executable,'-I','-B',__file__,controls[key],exe,model,str(n)],
              tail=6,timeout=70,env=env)
        rec=json.loads((s.root/(name+'.out')).read_bytes())
        if expected is None:expected=rec['output']
        need(rec['output']==expected and rec['selected']==20*n and rec['mode']==controls[key],'output mismatch')
        if not warm:
            results[controls[key]].extend(rec['durations'])
            jobs[name]=rec
    summary={k:{'p50':st.median(r),'p95':windows.quantile(r,.95),'n':len(r)} for k,r in results.items()}
    print('Client medians, ms, 800 matching IDs',summary,flush=True)
    return dict(client=summary,observations=jobs)
