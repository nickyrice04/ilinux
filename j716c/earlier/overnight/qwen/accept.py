"""Qualify the user's local client, with only fixed public inputs. No external I/O."""
from pathlib import Path
import os,sys,json,signal,subprocess as sp,time
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent),str(HERE.parents[1]/'qwen')]
from verified import check,Q
import guard as g
from guard import need
from service import resources

def run(app,key,args,text=b'',valid=True):
    g.check_lock()
    with g.lock():pass
    start=time.monotonic()
    while g.context()['temp']>=60:
        need(time.monotonic()-start<180,'warm start')
        time.sleep(.75)
    if valid:
        check()
        resources('gpu',True)
    p=sp.Popen([app,*args],stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,start_new_session=True)
    ts=time.monotonic()
    peak=0
    floor_mib=1<<30
    try:
        while True:
            body=g.context()
            peak=max(peak,body['temp'])
            floor_mib=min(floor_mib,body['available_mib'])
            try:
                out,err=p.communicate(text,timeout=.25)
                break
            except sp.TimeoutExpired:text=None
            need(time.monotonic()-ts<300,'worker timeout')
        elapsed=time.monotonic()-ts
        if valid and p.returncode:
            print('Failure in',key,err[-400:].decode('utf8','replace'),flush=True)
        need((p.returncode==0 and valid) or (p.returncode>0 and not valid and not out),'unexpected client status')
        need(b'\033' not in out,'terminal escape')
        g.check_lock()
        with g.lock():pass
        print(key,'exit',p.returncode,'s',round(elapsed,2),'peak C',peak,'min available MiB',floor_mib,flush=True)
        return out,err
    finally:
        if p.poll() is None:
            os.killpg(p.pid,signal.SIGTERM)
            try:p.wait(timeout=8)
            except sp.TimeoutExpired:
                os.killpg(p.pid,signal.SIGKILL)
                p.wait()

def main(which,kind):
    candidate=HERE.parents[1]/'qwen/eyelinux-qwen'
    app={'installed':Path.home()/'.local/bin/eyelinux-qwen','staged':candidate}[which]
    need(app.read_bytes()==candidate.read_bytes(),'different launcher')
    if kind=='interactive':
        terminal(app)
        return
    if kind=='negative':
        for name,args in [('modes',['--verify']),('group',['--batch']),('reused',['--reuse']),
                          ('both',['--document','--batch','--reuse']),('zero',['--max-tokens','0']),
                          ('excess',['--max-tokens','513']),('unexpected',['--check','--smoke'])]:
            run(app,name,args,valid=False)
        return
    if kind=='check':
        out,_=run(app,'ready',['--check'])
        need(b'Qwen4-35B-A3B' in out,'preflight missing')
        for name,args,payload in [('empty',[],b''),('large',[],b'a'*65537),('bad',[],b'\xff'),
                       ('context',[],b' ma '*4600),('missing',['--document'],b'{}')]:
            run(app,name,args,payload,False)
        return
    if kind in ('smoke','reference'):
        out,_=run(app,kind,['--smoke']+(['--reference'] if kind=='reference' else []))
        need(b'Exact answer and complete stop' in out,'smoke')
    elif kind=='prompt':
        out,err=run(app,'code',['--max-tokens','16'],b"Give only the printed output of this Python: print('garden'[1:4])\n")
        need(out.strip()==b'ard' and b'limit' not in err,'plain text or stop')
    elif kind in ('batch','checked','two','three'):
        sys.path.insert(0,str(Q))
        from branch import fixture
        document,questions,answers=fixture()
        n={'two':2,'three':3}.get(kind,4)
        questions,answers=questions[:n],answers[:n]
        payload=json.dumps(dict(document=document,questions=questions)).encode()
        checked=kind=='checked'
        args=['--document','--batch','--max-tokens','12']+(['--verify'] if checked else [])
        out,err=run(app,kind,args,payload)
        rows=list(map(json.loads,out.splitlines()))
        need(len(rows)==n and [r['answer'].strip() for r in rows]==answers,'wrong inventory')
        need(all(r['lanes']==n and r['stopped'] and r['shared_tokens']==1050 and r['compared']==checked
                 and not r['mismatch'] for r in rows),'branch quality drift')
        print(n,'exact 1079-position lookups. Verified independently',checked)
    elif kind in ('document','docs','unequal','control','full','reuse'):
        payload=json.dumps({'document':'Map: birch=R7, elm=K3, pine=C6, ash=W1, fir=M2, yew=H4.',
                      'questions':['Return just the code for '+n+'.' for n in ('birch','elm','ash','yew')]}).encode()
        checked=kind in ('document','full')
        flags=['--document','--max-tokens','12']+(['--verify'] if checked else [])
        if kind in ('control','full'):flags.append('--reference')
        if kind=='reuse':flags.append('--reuse')
        if kind=='unequal':
            data=json.loads(payload)
            data['questions'][0]+=' Reply with nothing else.'
            payload=json.dumps(data).encode('utf8')
            flags.append('--batch')
        out,err=run(app,kind,flags,payload)
        rows=list(map(json.loads,out.splitlines()))
        print('Public example',[(r['answer'][:38],r['stopped']) for r in rows],flush=True)
        need(len(rows)==4 and [x['question'] for x in rows]==[1,2,3,4],'record order')
        print('Shared prefix',rows[0]['shared_tokens'],'complete',sum(x['stopped'] for x in rows),
              'comparison',rows[0]['compared'],'mismatch',rows[0]['mismatch'],flush=True)
        # The earlier independent and reused controls reproduced a real wording
        # divergence on the third code on both decoders. It must fail verification
        # and return ALL the full prompt answers, without accepting the extra text.
        expected=['R7','K3','W1','H4']
        if kind=='reuse':expected[2]='The code for ash is **W1**.'
        need(all(r['compared']==checked and r['mismatch']==checked
                 and r['shared_tokens']==(46 if kind=='reuse' else 0) and r['stopped'] and r['lanes']==1
                 for r in rows),'order, stop, reporting or fallback error')
        need([r['answer'].strip() for r in rows]==expected,'answer or fallback drift')
    else:raise ValueError('task')

def terminal(app):
    # A new pseudo-terminal, never attached to a user's shell, window or session.
    import pty,select
    g.check_lock()
    with g.lock():pass
    check()
    ts=time.monotonic()
    while g.context()['temp']>=60:
        need(time.monotonic()-ts<160,'wait timeout')
        time.sleep(1)
    resources('gpu',True)
    master,slave=pty.openpty()
    p=None
    try:
        p=sp.Popen([app,'--max-tokens','16'],stdin=slave,stdout=sp.PIPE,stderr=sp.PIPE,start_new_session=True)
        os.close(slave)
        slave=-1
        buf=b''
        start=time.monotonic()
        while 'You › '.encode() not in buf:
            g.context()
            need(time.monotonic()-start<80 and p.poll() is None,'no terminal prompt')
            if select.select([p.stderr],[],[],.3)[0]:buf+=os.read(p.stderr.fileno(),4096)
        second=sp.run([app,'--check'],stdin=sp.DEVNULL,capture_output=True,timeout=4)
        need(second.returncode>0 and b'active' in second.stderr and not second.stdout,'second client not excluded')
        data=(b"What is 17 + 25? Reply only with the number.\n"
              b"Give only the printed output of this Python: print('garden'[1:4])\n\004")
        need(os.write(master,data)==len(data),'terminal write')
        while True:
            g.context()
            need(time.monotonic()-start<90,'terminal timeout')
            try:
                out,err=p.communicate(timeout=.25)
                break
            except sp.TimeoutExpired:pass
        need(p.returncode==0 and out.split()==[b'42',b'ard'] and b'limit' not in err,'interactive response')
        need(err.count('You › '.encode())==2,'wrong conversation count')
        with g.lock():pass
        g.check_lock()
        print('Two isolated terminal answers, busy-client exclusion and Ctrl+D verified.')
    finally:
        if p is not None and p.poll() is None:
            os.killpg(p.pid,signal.SIGTERM)
            try:p.wait(timeout=8)
            except sp.TimeoutExpired:
                os.killpg(p.pid,signal.SIGKILL)
                p.wait()
        os.close(master)
        if slave!=-1:os.close(slave)

if __name__=='__main__':
    os.umask(0o077)
    def stop(*_):raise SystemExit(143)
    for sig in (signal.SIGTERM,signal.SIGHUP):signal.signal(sig,stop)
    main(*sys.argv[1:])
