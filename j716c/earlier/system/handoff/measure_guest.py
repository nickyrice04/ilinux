"""Real locks, writes, watches and deadlines with a scripted controller in a private tmpfs."""
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
sys.path[:0]=['/','/opt']
from guest_test import D,load,init,cycle,request,status,set_limits
from guest import check,emit,ready

def one(name,delay,version,manager_delay):
    old=version=='original'
    with tempfile.TemporaryDirectory(dir='/tmp') as folder:
        m=load(Path(folder),D['old' if old else 'new'])
        init(m)
        w=None if old else m.Handoff(events=version!='fallback')
        if version=='watch':
            check(w.fd>=0)
        raised=name=='raised'
        if name!='cold':
            if name in ('raised','racing'):
                request(m,True)
                status(m,'work',2652000)
            else:status(m,'ready')
            set_limits(m,raised)
            cycle(m,raised)
            if name=='racing':
                # A cycle has just accepted the elevated request, with its
                # hardware writes still pending. The previous report is stock.
                request(m,True)
        else:status(m,'ready')
        if version=='watch':
            check(w.drain()==(name not in ('cold','racing')))
        errors=[]
        state={}
        begin=threading.Event()
        def until(goal):
            left=goal-time.monotonic()
            if left>0:time.sleep(left)
        def coordinator():
            try:
                check(begin.wait(1))
                until(start+delay)
                if name in ('raised','racing'):request(m)
                status(m)
                state['tick']=time.monotonic()
                if name=='racing':
                    until(state['tick']+.032)
                    set_limits(m,True)
                    cycle(m,True)
                    state['late_rise']=time.monotonic()
                if name in ('raised','racing','cold') or version=='fallback':
                    until(state['tick']+manager_delay)
                    set_limits(m)
                    cycle(m)
                state['done']=time.monotonic()
            except BaseException as e:errors.append(type(e).__name__)
        thread=threading.Thread(target=coordinator)
        thread.start()
        try:
            start=time.monotonic()
            begin.set()
            before=time.thread_time_ns()
            fd=m.inhibit() if old else w.inhibit()
            after=time.thread_time_ns()
            stop=time.monotonic()
            with fd:
                thread.join(1.5)
            check(not thread.is_alive() and not errors)
            if version=='watch':check(w.fd>=0)
            return {'name':name,'delay_ms':delay*1000,'mode':version,
                    'manager_ms':manager_delay*1000,'elapsed_ms':(stop-start)*1000,
                    'extra_ms':(stop-state['done'])*1000,'cpu_us':(after-before)/1000,
                    'tick_ms':(state['tick']-start)*1000,
                    'rose_after':stop<state.get('late_rise',stop)-.001}
        finally:
            if w is not None:w.close()
            thread.join(1.5)

def pairs(name):
    if name=='cold':
        return [(i/1000,t/1000) for i,t in [(30,20),(30,245),(30,495),(30,970)]]
    if name=='racing':return [(i/1000,.10) for i in (53,56,59,62,65,68,71,74,77,94)]
    return [(x/1000,.065 if name=='raised' else .1)
            for x in (2,53,20,76,31,88,11,61,43,94,99,6,49,37,68,24,84,57,16,72,28,8,66,89)]

if __name__=='__main__':
    name=D['scenario']
    check(name in ('stock','cold','racing','raised'))
    t0=ready()
    os.nice(19)
    os.sched_setaffinity(0,{1})
    rows=[]
    for i,(delay,md) in enumerate(pairs(name)):
        versions=['original','watch']
        if name=='cold':versions.append('fallback')
        for model in versions[::(-1 if i%2 else 1)]:rows.append(one(name,delay,model,md))
    check(not any(r['rose_after'] for r in rows if r['mode']!='original'))
    emit('result',start=t0,elapsed=time.monotonic()-t0,scenario=name,rows=rows)
