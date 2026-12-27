"""Compare AC desktop motion and automatic CPU profiles using identical video output."""
import argparse, contextlib, time, sys
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import motion
from trial import capture,need,validate_fixed,fixed_cmd,metrics,line
# Only T is the previous lit desktop. All other cases ask GTK apps for less motion.
CASES={'T':('S',False,'encode'),'B':('S',True,'encode'),
       'H':('H',True,'encode'),'J':('J',True,'encode'),
       'P':('H',True,'fast'),'Q':('J',True,'fast'),'U':('S',True,'fast')}
def run(sequence):
    need(0<len(sequence)<=28 and set(sequence)<=set(CASES),'unrecognized cases')
    need(motion.stored()=='' and motion.current()=='true','explicit settings or original changed')
    screen=motion.screen()
    with capture('combined') as r:
        for label in sequence:
            code,quiet,kind=CASES[label]
            r.settle(code,1.3,61)
            cmd,horizon=fixed_cmd(kind,18)
            first=len(r.obs)
            with (motion.quiet() if quiet else contextlib.nullcontext()):
                r.wait(8,lambda x:x['high']==[1992,1992,1980] and x['busy']<2.4 and x['C']<62,11)
                expected='v b '+('false' if quiet else 'true')
                need(motion.portal()==expected and motion.screen()==screen,'different desktop before job')
                job=r.run(cmd,21)
                validate_fixed(job,kind,18)
                r.wait(max(job['begin']+horizon,job['end']+7)-time.monotonic()+.2)
                need(motion.portal()==expected and motion.screen()==screen,'different desktop after job')
                obs=r.obs[first:]
                data=metrics(obs,job,horizon)
            need(motion.stored()=='' and motion.current()=='true','restore failed')
            line(r.log,event='desktop',label=label,code=code,quiet=quiet,kind=kind,threads=18,
                 job=job,horizon=horizon,metrics=data,screen=screen,restored=True)
            print(label,code,kind,*(f'{k}={v:.3f}'for k,v in data.items() if k in
                  ('s','J','equal_J','base_W','C','restored_s') and v is not None),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('sequence',help='T original, B reduced motion at stock, H and J automatic with reduced motion')
    run(p.parse_args().sequence)
