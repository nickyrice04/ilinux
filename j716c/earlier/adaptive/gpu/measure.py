"""Run the installed text kernels with the same generated tokens under CPU controls."""
import os,sys,contextlib,tempfile,time,subprocess,json,select,statistics as st,signal,argparse
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D),str(D.parents[1]/'qwen'),str(D.parent)]
import kernels,verified,service
import trial as tr
from trial import need,capture,line,lab
from gpu.fixture import accepted

def receive(r,p,deadline):
    start=time.monotonic()
    last=start-1
    while True:
        q=r.sample()
        if q['t']-last>=.3:
            service.resources('gpu')
            last=q['t']
        need(q['t']-start<deadline,'model timeout')
        if select.select([p.stdout],[],[],.09)[0]:
            value=p.stdout.readline(4096)
            need(value.endswith(b'\n'),'worker stopped. Inspect the local error log.')
            x=json.loads(value)
            r.sample()
            return x

@contextlib.contextmanager
def model(r):
    r.settle('S',1.5,60)
    verified.check()
    kernels.check()
    service.resources('gpu',True)
    with tempfile.TemporaryDirectory(prefix='qbench-',dir=verified.LAB) as tmp, \
         (r.folder/'worker.log').open('x') as err:
        env=service.environment('gpu',tmp)
        env.update(MLX_OMARCHY_NO_MLXLM_WARNING='1',MLX_OMARCHY_ENABLE_COMPILE='1')
        p=subprocess.Popen([service.python('gpu'),'-I','-B','-u',D/'worker.py'],env=env,
                            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,start_new_session=True)
        try:
            loaded=receive(r,p,65)
            need(loaded['event']=='ready','load failed')
            line(r.log,**loaded)
            print('Loaded s',round(loaded['seconds'],2),flush=True)
            yield p
            p.stdin.write(b'end\n')
            p.stdin.flush()
            need(p.wait(timeout=10)==0,'shutdown failed')
        finally:
            if p.poll() is None:
                p.terminate()
                try:p.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
            p.stdin.close()
            p.stdout.close()

def one(r,p,code,shape,warm=False):
    r.settle(code,3.2,61)
    p.stdin.write((shape+'\n').encode('ascii'))
    p.stdin.flush()
    row=receive(r,p,18)
    need(row['event']=='decoded' and f"{row['batch']}x{row['prompt_tokens']}"==shape,'wrong workload')
    accepted(row)
    a,b=row['begin'],row['end']
    horizon=12 if shape=='1x128' else 16
    r.wait(max(7.2,a+horizon+.2-time.monotonic()))
    obs=[x for x in r.obs if a<=x['t']<=b]
    need(obs and all(x['mode']==code for x in obs),'unexpected CPU mode')
    thru=lab.window(r.obs,a,b+7)
    fixed=lab.window(r.obs,a,a+horizon)
    data=dict(s=b-a,J=thru['J'],equal_J=fixed['J'],C=fixed['peak'],base_W=lab.window(r.obs,a-2.5,a)['W'],
              rate=row['decode_aggregate_tps'],first=row['first_token_ms'],**tr.recover(r.obs,a,b))
    line(r.log,event='warm' if warm else 'qwen',code=code,job=row,metrics=data,horizon=horizon)
    print('warm' if warm else code,*(f'{k}={x:.2f}' for k,x in data.items() if x is not None),flush=True)

def run(shape,sequence):
    need(set(sequence)<=set('SHEAJF') and len(sequence)<=24,'unsupported sequence')
    with capture('local-'+shape) as r:
        r.limit=79
        with model(r) as p:
            one(r,p,'S',shape,True)
            for code in sequence:one(r,p,code,shape)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('sequence')
    p.add_argument('--shape',choices=['1x128','4x128','1x512'],default='1x128')
    args=p.parse_args()
    run(args.shape,args.sequence)
