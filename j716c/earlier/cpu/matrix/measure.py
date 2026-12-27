"""Verify full FP32 outputs and measure aggregate 256 x 256 matrix multiplication."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from lab import *
from analyze import records,medians
CHECK=HERE/'check'
SHA='ff227941c58ff59aacdb7cb3d96a0597d4c95e1063f851b4d5369465fd1e5b8b'
RESULT='606d5c946fa9e28c'
def check_value(cmd,v):
    mode,n,work,pin=map(int,cmd[1:])
    need(cmd[0]==str(CHECK) and v['digest']==RESULT and
         [v[k]for k in ('mode','threads','products','pin')]==[mode,n,work,pin] and
         len(v['workers'])==n and all(w[2]>0 for w in v['workers']) and
         sum(w[2]for w in v['workers'])==work and 0<v['s']<15 and
         math.isclose(2*256**3*work*1e-9,v['s']*v['rate'],rel_tol=.000001),'FP32 result')
    if pin:
        want=[2,8,15,4,9,16,3,11,14,0,10,17,5,6,13,1,7,12][:n]
        if pin==2:want=[8,15,2][:n]
        elif n==1:want=[15]
        need([(w[0],w[1]) for w in v['workers']]==[(i,i)for i in want],'placement')
def read_summary(folder):
    rows,m=records(folder)
    check=folder.name.startswith('matcheck-')
    if check:need(''.join(r['mode'] for r in rows)=='ABBABAAB','order')
    groups={};pairs=[]
    for r in rows:
        j=r['job']
        v=j['output']
        check_value(j['argv'],v)
        name=f"{v['mode']}-{v['threads']:02d}-{v['pin']}"
        start=j['begin'];end=j['end']
        need(v['s']<=end-start and all(tuple(x['maximum'])==BASE and x['request']==2100000
             for x in m if start<=x['t']<=end),'timing or policy')
        out=dict(s=v['s'],rate=v['rate'],wall=end-start)
        if check:
            result=window(m,start,end+6)
            pre=window(m,start-2.5,start)
            need(v['products']==36000 and result==r['system'] and result['updates']>=6,'energy')
            out.update(J=result['J'],C=result['peak'],pre_W=pre['W'],above_J=result['J']-pre['W']*result['s'])
            pairs.append(dict(mode=r['mode'],case=name,**out))
        groups.setdefault(name,[]).append(out)
    report={k:medians(v) for k,v in groups.items()}
    for k,v in sorted(report.items(),key=lambda kv:-kv[1]['rate']):
        print(k,*(f'{n}={x:.3f}'for n,x in v.items()))
    (folder/'report.json').write_text(json.dumps(dict(medians=report,jobs=pairs),indent=2)+'\n')
def run(alt=None):
    tag='matcheck' if alt else 'matscreen'
    if alt:
        trials=[(label,(0,18,0) if label=='A' else alt,36000)for label in 'ABBABAAB']
    else:
        params=[(0,18,0),(0,18,1)]+[(m,t,p)for m in [1,2] for t,p in
          [(1,1),(3,1),(6,1),(9,1),(12,1),(18,1),(3,0),(6,0),(12,0),(18,0),(2,2)]]
        trials=[('test',k,4500 if not k[0]else 9000)for k in params+params[::-1]]
    with acquire():
        sanity()
        need(hashlib.sha256(CHECK.read_bytes()).hexdigest()==SHA,'changed kernel')
        sp.run([CHECK,'--check'],check=True,timeout=3)
        with Session(tag)as s:
            for label,(mode,t,p),jobs in trials:
                s.rest(3 if alt else .11,lambda x:x['C']<(64 if alt else 71))
                cmd=list(map(str,(CHECK,mode,t,jobs,p)))
                j=s.run(cmd,timeout=12,validator=check_value)
                result=None
                if alt:
                    s.rest(6.13)
                    result=window(s.rows,j['begin'],j['end']+6)
                    print(label,round(j['output']['rate'],2),'GFLOP/s',round(result['J'],2),'J',flush=True)
                s.record(mode=label,job=j,system=result)
            s.rest(.1,lambda x:x['C']<64)
            s.done()
    read_summary(s.folder)
if __name__=='__main__':
    signals()
    if len(sys.argv)==1:run()
    elif sys.argv[1]=='--report':read_summary(Path(sys.argv[2]))
    elif len(sys.argv)==4:run(tuple(map(int,sys.argv[1:])))
    else:raise SystemExit('expected mode threads pin')
