"""Exercise the real interactive handover in an isolated synthetic terminal."""
import errno,signal,sys,os,time,pty,subprocess as sp,json,select
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
from trial import need,lab,m,c,preflight,service
PROMPT=b'What is 17 + 25? Reply only with the number.\n'
def check(single=False):
    os.umask(0o077)
    before=preflight()
    sel=c.selection()
    timing=c.timing()
    need(sel in ('adaptive','efficient','auto') and c.WAKE.read_bytes()==b'1','automatic mode required')
    extra=c.single() if c.SINGLE.exists() and sel=='adaptive' else 0
    need(not single or extra>2964,'a selected single-thread allowance is required')
    out=[]
    pending=b''
    prev=m.counters()
    phase='loading'
    def sample():
        nonlocal prev
        x,prev=m.read(prev)
        s=c.status()
        need(x['ac'] and x['panel'] and -1<x['age']<2.8 and 0<x['C']<76 and
             not any(x['events'].get(k,0) for k in ('hard','down','sensor-lost')) and
             x['request'] in (2100,2304,2652,2964,extra) and max(x['high'])<=max(2964,extra) and
             s['profile']==c.MODES[sel].decode(),'guard stopped test')
        out.append({k:x[k]for k in ('t','C','request','high','applied')}|dict(state=s['state'],stage=phase))
        return s['state']
    def wait_for(token,deadline=15):
        nonlocal pending
        begin=time.monotonic()
        while token not in pending:
            sample()
            need(time.monotonic()-begin<deadline,'test prompt timeout')
            if select.select([master],[],[],.045)[0]:
                try:buf=os.read(master,4096)
                except OSError as exc:
                    if exc.errno==errno.EIO:buf=b''
                    else:raise
                if not buf:
                    raise RuntimeError('TTY ended early. '+pending[-240:].decode('utf8','replace'))
                pending+=buf
                need(len(pending)<16384,'excessive response')
        data,pending=pending.split(token,1)
        return data
    def until(predicate,seconds=6):
        end=time.monotonic()+seconds
        while not predicate(sample()):
            need(time.monotonic()<end,'transition timed out')
            time.sleep(.06)
    def close(p):
        if p.poll() is None:
            os.killpg(p.pid,signal.SIGTERM)
            try:p.wait(timeout=5)
            except sp.TimeoutExpired:
                os.killpg(p.pid,signal.SIGKILL)
                p.wait(timeout=2)
    until(lambda x:x=='ready' and out[-1]['C']<60,100)
    master,slave=pty.openpty()
    cmd=[Path.home()/'.local/bin/eyelinux-qwen','--max-tokens','16']
    p=sp.Popen(cmd,stdin=slave,stdout=slave,stderr=slave,start_new_session=True)
    os.close(slave)
    try:
        wait_for('You › '.encode(),65)
        need(any(q['state']=='inhibited' for q in out),'no load guard')
        phase='waiting'
        until(lambda x:x=='ready' and out[-1]['C']<(58 if single else 62),80)
        print('Interactive client ready. Limits released while waiting.',flush=True)
        cmd=lab.work(0,0,1,1400) if single else lab.work(0,0,6,475)
        proc=sp.Popen(cmd,stdout=sp.PIPE,stderr=sp.PIPE,start_new_session=True)
        start=time.monotonic()
        try:
            while proc.poll() is None:
                sample()
                need(time.monotonic()-start<9,'CPU test did not complete')
                try:proc.wait(timeout=.055)
                except sp.TimeoutExpired:pass
            data,err=proc.communicate(timeout=2)
            need(proc.returncode==0 and not err,'CPU test failed')
            lab.validate(cmd,json.loads(data))
            need(any(q['stage']=='waiting' and q['high'][0]>1992 for q in out),'no response')
            if single:
                need(any(q['stage']=='waiting' and max(q['high'])>2964 for q in out),'no light burst')
        finally:close(proc)
        phase='answer'
        os.write(master,PROMPT)
        wait_for('Qwen › '.encode())
        # The pre-select sample can predate the child's acknowledgement by one
        # poll interval. Take the boundary observation upon receipt of the cue.
        sample()
        need(out[-1]['high']==[1992,1992,1980] and out[-1]['request']==2100 and
             out[-1]['applied']==2100 and out[-1]['state']=='inhibited','not stock at cue '+str(out[-1]))
        answer=wait_for('You › '.encode()).strip()
        need(answer==b'42' and any(q['stage']=='answer' and q['state']=='inhibited' for q in out),'guard or answer')
        phase='done'
        until(lambda x:x=='ready')
        os.write(master,b'\x04')
        until(lambda _:p.poll() is not None,15)
        need(p.returncode==0,'exit status')
        until(lambda x:x=='ready')
    finally:
        close(p)
        os.close(master)
    after=service()
    need(before['MainPID']==after['MainPID'] and lab.thermal.original(),'handover final checks')
    need(timing==c.timing() and c.selection()==sel,'timing or mode changed')
    report=dict(profile=sel,timing=timing,selected_single_mhz=extra,peak_C=max(q['C'] for q in out),answer_checked=True,exit=0,workers=int(cmd[3]),
                peak_wait_mhz=max(max(q['high']) for q in out if q['stage']=='waiting'),
                original_before_answer=True,profile_resumed=True,seconds=out[-1]['t']-out[0]['t'])
    print(report,flush=True)
    dest=D.parent/'runs'/('prompt-'+str(time.time_ns())+'.json')
    dest.write_text(json.dumps(dict(summary=report,trace=out),separators=(',',':'))+'\n')
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--single']),'unexpected arguments')
    check(bool(sys.argv[1:]))
