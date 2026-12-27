"""Use generated token arrays only. Each client acquires the normal service lock."""
import os,json,sys,time,signal,subprocess as sp,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import guard as g
from guard import need
import linux
MODEL=g.ROOT/'build/local-llama-v10/fixture.gguf'
def ask(runner,args,text=b'',ok=True):
    g.check_lock()
    start=time.monotonic()
    while True:
        temp=g.context()['temp']
        if temp<62:break
        need(time.monotonic()-start<150,'cooldown timeout')
        time.sleep(.8)
    env={k:v for k,v in os.environ.items() if not k.startswith(('LD_','LLAMA_','GGML_','MATCH_'))}
    p=sp.Popen([*runner,*args],stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,env=env,
               cwd=g.ROOT,start_new_session=True)
    begin=time.monotonic()
    peak=temp
    try:
        while True:
            peak=max(peak,g.context()['temp'])
            try:out,err=p.communicate(text,timeout=.25);break
            except sp.TimeoutExpired:text=None
            need(time.monotonic()-begin<95,'client timeout')
        if ok and p.returncode:print(err.decode(errors='replace')[-400:],flush=True)
        need((p.returncode==0)==ok and (ok or p.returncode>0 and not out),'unexpected status or partial result')
        print(' '.join(str(a) for a in args if a!=MODEL),'exit',p.returncode,'elapsed',round(time.monotonic()-begin,3),
              's, peak',peak,'C',flush=True)
        g.check_lock()
        g.context()
        with g.lock():pass
        return out
    finally:
        if p.poll() is None:
            os.killpg(p.pid,signal.SIGTERM)
            p.wait(timeout=8)
def run(which,scope):
    installed=[Path.home()/'.local/bin/eyelinux-complete']
    staged=[sys.executable,'-I','-B',g.LOG/'batch/local.py']
    runner={'installed':installed,'staged':staged}[which]
    need(MODEL.resolve()==linux.fixture_path().resolve(),'fixture location')
    with MODEL.open('rb') as f:
        need(hashlib.file_digest(f,'sha256').hexdigest()=='6e1c1553d0709e2c3f06513b3d32e2d18fbba812a0d6f884e03acfabaebb14b6','bad fixture')
    if scope in ('smoke','base'):
        print(ask(runner,['--smoke']).decode().strip(),flush=True)
        if scope=='base':return
        print(ask(runner,['--smoke','--batch']).decode().strip(),flush=True)
        return
    need(scope=='shapes','unknown tests')
    def call(rows,flags):
        data=b''.join(json.dumps({'tokens':row}).encode()+b'\n' for row in rows)
        raw=ask(runner,[MODEL,'--max-tokens','4',*flags],data)
        return list(map(json.loads,raw.splitlines()))
    prefix=[1]+[444+i for i in range(60)]
    for lengths,method in [([21,22,23,25],'whole'),([32]*4,'four')]:
        rows=[prefix+[2300+i*64+k for k in range(n)] for i,n in enumerate(lengths)]
        whole=call(rows,[])
        candidate=call(rows,['--batch'])
        need(len(whole)==len(candidate)==4,'incomplete answers')
        for a,b in zip(whole,candidate):
            need((a['tokens'],a['eog'])==(b['tokens'],b['eog']),'answers differ')
            need(not b['mismatch'] and b['strategy']==method,'wrong routing')
        print('Exact answers and EOG with',method,flush=True)
    ask(runner,[MODEL,'--batch'],b'{"tokens":[1,2]}\n'*3,False)
    ask(runner,[MODEL,'--batch','--reuse'],b'{"tokens":[1,2]}\n'*4,False)
if __name__=='__main__':
    def stop(*a):raise SystemExit(143)
    for sig in (signal.SIGHUP,signal.SIGTERM):signal.signal(sig,stop)
    run(*sys.argv[1:])
