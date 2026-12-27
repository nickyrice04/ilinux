"""Linux, same 41-token prompt, pair timing and fresh decoder state as the Metal run."""
import sys,time
from verified import ROOT
sys.path.insert(0,str(ROOT/'benchmarks/match'))
import resume

def replay(net,codec,emit):
    task=resume.TASK
    old=resume.reference()['rows'][task]
    prompt=codec.chat(resume.quality.CASES[task][0])
    check=resume.need
    digest=resume.digest
    check(len(prompt)==41 and digest(prompt)==old['input_sha256'] and old['pass'] and old['tokens']==1,'different input')
    records=[]
    expected=None
    def log(**r):
        records.append(r)
        emit(**r)
    counter=resume.disk_counter()
    def answer():
        nonlocal expected
        n=counter()
        start=time.perf_counter_ns()
        (ids,),r=resume.decode(net,[prompt],2)
        done=time.perf_counter_ns()
        m=counter()
        if expected is None:expected=ids
        check(n is not None and m is not None and m>=n>=0,'I/O unavailable')
        check(ids==expected and len(ids)==2 and ids[0] not in resume.STOP_IDS and
              ids[1] in resume.STOP_IDS and digest(codec.decode(ids[:1]))==old['output_sha256'],
              'wrong answer or stop')
        return dict(begin=start,end=done,first_ms=r['first_token_ms'],read_bytes=m-n)
    log(type='setup',revision=resume.MANIFEST['revision'],task=task,positions=len(prompt),
        input_sha256=digest(prompt),runtime=resume.version('mlx-omarchy'))
    answer()
    for i in range(8):
        time.sleep(8)
        previous=answer()
        for pause in resume.schedule(i):
            if pause:time.sleep(pause/1000)
            a=answer()
            b=answer()
            log(type='pair',block=i,pause=pause,prior_end=previous['end'],first=a,second=b,verified=True)
            previous=b
    log(type='complete',pairs=32,timed_ids=128)
    data=resume.validate(records)
    emit(protocol='idle-gap',**data)
