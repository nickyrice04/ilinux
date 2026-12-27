"""Same amount of NEON arithmetic. Change policy and implementation independently."""
import argparse,json,sys
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from trial import capture,fixed,need
CHOICES={'S':('S','work'),'H':('H','work'),'V':('S','vector'),'A':('H','vector'),'F':('F','vector')}
def check_job(e,first):
    x=json.loads(e['job']['value'])
    y=json.loads(first['job']['value'])
    need((e['code'],e['kind']) in CHOICES.values() and e['threads']==18 and e['horizon']==17 and
         x['checksum']==2989735056000 and x['chunks']==29700 and x['iters']==1048576 and
         all(x[k]==y[k]for k in ('threads','chunks','iters','checksum','GFLOPs')),'not matched work')
def run(seq):
    need(1<=len(seq)<=32 and set(seq)<=set(CHOICES),'S or H for stock/adaptive, V or A for alternate + stock/adaptive')
    with capture('arithmetic') as r:
        folder=r.folder
        for key in seq:fixed(r,*CHOICES[key],18,'arithmetic')
    from report import compute
    out=compute(folder)
    (folder/'report.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('sequence',nargs='?',default='SHVAAVHSVASHHSAV')
    run(p.parse_args().sequence)
