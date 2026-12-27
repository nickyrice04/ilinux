"""Bounded consecutive video jobs. Use normal AC controls and verify each compressed bitstream."""
import argparse, json, sys, time, statistics as st
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from trial import capture,need,line,lab,validate_fixed,fixed_cmd,recover,encode

def command(kind,code):
    if kind!='efficient':return fixed_cmd(kind,18)[0]
    import placement
    need(code in ('S','H'),'compare stock system with adaptive private only')
    return placement.cmd('S' if code=='S' else 'Z')

def verify_video(job,kind,code):
    if kind=='efficient':
        need(job['argv']==command(kind,code) and job['value']==encode.KNOWN,
             'wrong encoder choice or different bitstream')
    else:validate_fixed(job,kind,18)

def inputs():
    import placement
    return placement.validate('SZ')

def stats(rows,jobs,code,kind):
    for job in jobs:
        verify_video(job,kind,code)
    need(all(0<=q['begin']-p['end']<.2 for p,q in zip(jobs,jobs[1:])),'job gap')
    a,b=jobs[0]['begin'],jobs[-1]['end']
    horizon=len(jobs)*17+7
    need(a<b<a+horizon-7,'overlong run')
    d=[x for x in rows if a<=x['t']<=b]
    need(d and all(x['mode']==code for x in d),'unexpected mode')
    hot=[x for x in rows if a<=x['t']<=b+7]
    thru=lab.window(rows,a,b+7)
    at=lab.window(rows,a,a+horizon)
    checkpoints=[job['end']-job['begin'] for job in jobs]
    return dict(jobs=len(jobs),s=b-a,first_s=checkpoints[0],last_s=checkpoints[-1],
                fps=len(jobs)*2400/(b-a),J=thru['J'],equal_J=at['J'],base_W=lab.window(rows,a-4,a)['W'],
                C=max(x['C'] for x in hot),fan_rpm=max(max(x['fans']) for x in hot),
                above_stock=100*st.mean(x['high'][0]>1992 for x in d),
                at_2652=100*st.mean(x['high'][0]==2652 for x in d),
                at_2304=100*st.mean(x['high'][0]==2304 for x in d),
                **recover(rows,a,b))

def measure(modes,count,kind):
    need(set(modes)<=set('SHAJE') and 0<len(modes)<=8 and 2<=count<=10 and
         kind in ('encode','fast','efficient'),'unsupported run')
    if kind=='efficient':
        need(modes=='SHHSHSSH' and count==6,'use four paired groups of six videos')
        receipt=inputs()
    with capture('steady-'+kind) as r:
        if kind=='efficient':
            r.limit=73
            line(r.log,event='encoders',inputs=receipt)
        for code in modes:
            cmd=command(kind,code)
            r.settle(code,5,57 if kind=='efficient' else 60)
            first=max(0,len(r.obs)-55)
            jobs=[]
            for i in range(count):
                job=r.run(cmd,20)
                verify_video(job,kind,code)
                jobs.append(job)
                line(r.log,event='pass',kind=kind,code=code,index=i,job=job)
                print(code,i+1,round(job['end']-job['begin'],3),'s',r.obs[-1]['C'],'C',r.obs[-1]['high'],flush=True)
            a,b=jobs[0]['begin'],jobs[-1]['end']
            r.wait(max(a+count*17+7,b+7)-time.monotonic()+.2,timeout=190)
            data=stats(r.obs[first:],jobs,code,kind)
            need(data['restored_s'] is not None,'restore not seen')
            line(r.log,event='steady',code=code,kind=kind,jobs=jobs,metrics=data)
            print({k:round(x,3) for k,x in data.items() if x is not None},flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('sequence')
    p.add_argument('--count',type=int,default=6)
    p.add_argument('--kind',choices=['encode','fast','efficient'],default='encode')
    a=p.parse_args()
    measure(a.sequence,a.count,a.kind)
