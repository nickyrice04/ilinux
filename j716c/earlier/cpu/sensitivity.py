"""Recompute paired energy at both the job boundary and the same clock time."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from analyze import *
CASES={
    'arithmetic':('fixed-pnz9hhqe',8.5,6),
    'c_matrix':('matcheck-jaqtpbkm',6.5,6),
    'python_matrix':('pythonmm-pmmndx8v',6.5,6),
    'encoder':('xmeasure-r0l4vm5q',24,7),
}
def replay(name,tag,length,tail):
    rows,m=records(HERE/'runs'/tag)
    need(len(rows)==8,'not eight runs')
    def label(r):
        if name=='encoder':return r['label']
        if name=='python_matrix':return {'numpy':'A','local':'B'}[r['job']['output']['method']]
        return r['mode']
    need(''.join(map(label,rows))=='ABBABAAB','order has changed')
    out=[];groups={'A':[],'B':[]}
    for row in rows:
        j=row['job'];a=j['begin'];z=j['end']
        need(z+2.9<a+length and all(tuple(q['maximum'])==BASE and q['request']==2100000 for q in m if a<=q['t']<=a+length),'short tail or changed conditions')
        fixed=window(m,a,a+length);whole=window(m,a,z+tail)
        idle=window(m,a-2.4,a)
        need((row.get('system')==whole if 'system'in row else row['stats']['J']==whole['J']),'repeatability')
        line=dict(wall_s=z-a,job_J=whole['J'],fixed_J=fixed['J'],before_W=idle['W'],
                above_pre_J=whole['J']-idle['W']*whole['s'])
        groups[label(row)].append(line)
        out.append(dict(label=label(row),**line))
    pairs=[]
    for a,b in zip(groups['A'],groups['B']):
        pairs.append({k:b[k]-a[k] for k in a})
    med={k:medians(v)for k,v in groups.items()}
    return dict(tag=tag,fixed_s=length,tail_s=tail,medians=med,pairs=pairs,measurements=out)
def main():
    results={}
    for name,args in CASES.items():
        r=replay(name,*args)
        results[name]=r
        print(name)
        for key in ('wall_s','job_J','fixed_J','above_pre_J'):
            a,b=[r['medians'][k][key]for k in 'AB']
            print(key,'%.3f -> %.3f saved %.2f%%'%(a,b,100*(1-b/a)),sum(p[key]<0 for p in r['pairs']))
    tmp=HERE/'sensitivity.new'
    with tmp.open('x')as f:json.dump(results,f,indent=2,allow_nan=False)
    tmp.replace(HERE/'sensitivity.json')
if __name__=='__main__':os.umask(0o077);main()
