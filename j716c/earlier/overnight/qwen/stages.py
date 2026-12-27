"""Compare the time to enqueue each exact token with the wait for its output."""
import time,statistics as st

def run(net,mode,emit):
    from replay import mx,prompts,cool,require,digest
    rows=prompts(128,1,248320)
    ref=None
    for i,step in enumerate((1,2,4,4,2,1)):
        net.submit_every=step
        cool(mode,6)
        net.reset()
        net.forward([rows[0][:-1]])
        mx.eval(net.cache)
        token=rows[0][-1]
        work=[]
        ids=[]
        for j in range(32):
            c=time.thread_time_ns()
            p=time.process_time_ns()
            t=time.perf_counter_ns()
            y=net.forward([[token]])
            pick=mx.argmax(y,axis=-1)
            ok=mx.all(mx.isfinite(y))
            a=time.perf_counter_ns()
            mx.eval(pick,ok)
            require(ok.item(),'invalid logits')
            token=pick.item()
            b=time.perf_counter_ns()
            r=time.process_time_ns()
            d=time.thread_time_ns()
            work.append([(v-u)*.001 for u,v in ((t,a),(a,b),(t,b),(p,r),(c,d))])
            ids.append(token)
        if ref is None:ref=ids
        require(ids==ref,'changed output')
        med=[round(st.median(row),1) for row in zip(*work[2:])]
        emit(protocol='decode-stages',order=i,layers=step,output_sha256=digest([ids]),
             submit_us=med[0],wait_us=med[1],total_us=med[2],cpu_us=med[3],thread_us=med[4])

def screen(net,mode,task,emit):
    from replay import mx,prompts,cool,require,digest,decode
    from pathlib import Path
    import os
    orig=os.sched_getaffinity(0)
    ref=None
    rows=prompts(128,1,248320)
    # The caller's affinity only. No frequency or priority changes.
    groups={0:orig,1:orig&set(range(12,18)),2:orig&set(range(6))}
    seq=(0,1,2,2,1,0,1,0,0,1) if task=='affinity' else (0,0,0)
    try:
        for i,which in enumerate(seq):
            if task=='affinity':os.sched_setaffinity(0,groups[which])
            temp=cool(mode,4)
            core=lambda:int(Path('/proc/thread-self/stat').read_text().rsplit(')',1)[1].split()[36])
            before=core()
            start=time.process_time()
            out,row=decode(net,rows,32,split=True)
            cpu=time.process_time()-start
            if ref is None:ref=out
            require(out==ref,'answer changed')
            emit(protocol=task,order=i,setting=which,core_at_start=before,core_at_end=core(),
                 cpu_s=round(cpu,4),temp=temp,**row)
    finally:
        if task=='affinity':os.sched_setaffinity(0,orig)
