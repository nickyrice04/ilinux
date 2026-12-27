"""Observe an explicit stock reduction by the *installed* services.

The controller can label a deliberate withdrawal by the thermal manager
as a missing acknowledgement. Only the two mixed-load tests use this
observer. A missing or ambiguous witness still ends the trial. There is
no control output, profile selection, or change to the running services.
"""
import collections, ctypes, json, os, select, struct, threading, time
import governor as g
from trial import m, c, need

STOCK=[1992,1992,1980]
REDUCED=('telemetry unavailable','guard hold')
def wall():return time.clock_gettime(time.CLOCK_BOOTTIME)

def verify_step(row,level):
    """One 65 ms control step can already be in flight at withdrawal."""
    s=row['thermal']
    need(row['request']==2100000 and row['ac']==1 and row['panel']>0 and
         1<row['C']<66 and 1<g.health(s,row['wall'])<66 and
         -.1<row['wall']-s['t']<.19 and level in c.BURSTS[1:4] and
         s['requested_khz']==level*1000 and s['cap_khz']==2304000 and
         all(a<=x<=b for x,a,b in zip(row['high'],STOCK,[2304,2304,2292],strict=True)),
         'unexpected in-flight limit')

def witness():
    """Sample the actual decision at delivery, independently of the trial."""
    now=wall()
    path=g.STATE
    s=json.loads(path.read_bytes())
    if s['requested_khz']!=2100000:return None
    info=c.status()
    receipt=c.SUMMARY.with_name('light-ok')
    try:value,sent,started=json.loads(receipt.read_bytes())
    except FileNotFoundError:return None
    if not 0<=now-sent<.35 or now-started<2.4:return None
    return dict(when=now,wall=time.time(),decision=s,info=info,receipt=[value,sent,started],
                low=m.freq('min'),high=m.freq('max'),requested=int(g.REQ.read_bytes()),
                ac=int(m.POWER.read_bytes()),panel=int(m.PANEL.read_bytes()))

def confirm(e,q,prev,limit):
    now=e['when']
    decision=e['decision']
    status=e['info']
    value,sent,start=e['receipt']
    need(limit in c.BURSTS[1:] and value==limit*1000 and
         2.45<now-start<7.11 and start<=sent<=now and now-sent<.35,
         'missing fresh single-thread receipt')
    # The independent 66 C cutoff is a deliberate reduction too. Keep
    # the same 73 C abort limit used throughout an extra burst, even
    # after all three ceilings have already dropped to stock.
    need(e['ac']==1 and e['panel']==q['panel']>0 and
         1<g.health(decision,e['wall'])<73 and -.1<e['wall']-decision['t']<.20 and
         decision['requested_khz']==2100000 and decision['cap_khz']==1992000 and
         e['high']==STOCK,'unconfirmed stock decision')
    need(0<=q['observed_stock']['when']-now<.32 and status['profile']=='H' and
         ((status['state']=='work' and status['request_khz']==value and
           e['requested'] in (2100000,value) and now-status['since']>2.4)
          or (status['state'] in REDUCED and e['requested']==status['request_khz']==2100000
              and abs(now-status['since'])<.025)), 'unmatched stock decision')
    need(any(0<=q['t']-r['t']<.36 and r['request']==limit and r['mode']=='H' and
             r['state']=='work' and r['applied']==limit and min(r['high'])>1980
             for r in prev),'no preceding single-thread acknowledgement')
    for x in q['observed_stock'].get('in_flight',[]):
        verify_step(x,limit)
        need(x['panel']==q['panel'] and now<=x['when']<=q['observed_stock']['when']<x['when']+.11,
             'control step not confirmed at stock')

def check_stock(q,first):
    proof=q['observed_stock']
    detail=proof['thermal']
    need(q['mode']=='H' and q['ac']==1 and q['panel']>0 and q['state'] in REDUCED and
         q['request']==q['applied']==2100 and q['high']==STOCK and
         q['fans']==detail['fans_rpm'] and 1<q['C']<73 and 1<q['temp']<73 and
         detail['requested_khz']==proof['request']==2100000 and detail['cap_khz']==1992000 and
         1<g.health(detail,proof['wall'])<73 and
         0<=proof['when']-first<5.4,'unconfirmed or prolonged return to stock')

def review(trace,limit):
    """Recheck recorded decisions separately from the live observer."""
    periods=[]
    active=None
    for i,q in enumerate(trace):
        if q['state'] not in REDUCED:
            need('observed_stock' not in q,'mislabelled reduction')
            if active is not None:
                need(q['mode']=='H' and q['state'] in ('ready','observing','work') and
                     q['t']-active['t']<5.6,'no recovery from stock hold')
                active['s']=q['t']-active['t']
                active=None
            continue
        need('observed_stock' in q,'unverified reduction')
        if active is None:
            w=q['observed_stock']['witness']
            confirm(w,q,trace[max(0,i-5):i],limit)
            active=dict(t=q['t'],when=w['when'],C=w['decision']['die_c'],
                        raised_min=any(n>300 for n in w['low']))
            periods.append(active)
        check_stock(q,active['when'])
    need(active is None,'incomplete recovery')
    return dict(holds=periods,count=len(periods),seconds=sum(p['s']for p in periods))

class Observe:
    """Watch replacements of thermal.json without a high-frequency sampling loop."""
    def __init__(self,r):
        self.r=r
        self.stop=threading.Event()
        self.failure=self.active=None
        self.recent=collections.deque(maxlen=6)
        self.thread=threading.Thread(target=self.watch,daemon=True)
    def __enter__(self):
        self.index=len(self.r.obs)
        lib=ctypes.CDLL(None,use_errno=True)
        self.fd=lib.inotify_init1(os.O_CLOEXEC|os.O_NONBLOCK)
        need(self.fd>=0,'cannot observe thermal decisions')
        try:
            need(lib.inotify_add_watch(self.fd,os.fsencode(g.STATE.parent),0x80)>0,
                 'missing thermal directory')
            self.thread.start()
        except BaseException:
            os.close(self.fd)
            raise
        self.r.observer=self
        return self
    def __exit__(self,ty,*_):
        self.r.observer=None
        self.stop.set()
        self.thread.join(1.)
        os.close(self.fd)
        if ty is None:
            need(self.failure is None and not self.thread.is_alive(),'observer failed')
            review(self.r.obs[self.index:],self.r.burst)
    def watch(self):
        try:
            while not self.stop.is_set():
                if not select.select([self.fd],[],[],.1)[0]:continue
                events=os.read(self.fd,16384)
                i=0
                while i<len(events):
                    _,mask,_,size=struct.unpack_from('iIII',events,i)
                    need(mask==0x80 and i+16+size<=len(events),'lost thermal notification')
                    name=events[i+16:i+16+size].rstrip(b'\0')
                    i+=16+size
                    if name!=b'thermal.json':continue
                    w=witness()
                    if w is not None:self.recent.append(w)
        except Exception as ex:
            self.failure=str(ex)
    def publication(self,info):
        self.pending=[]
        if self.active is not None or info['state']!='telemetry unavailable':return
        start=wall()
        # Directly verify the manager's next publication before taking the
        # regular sample. No writes. Record any in-flight step for replay.
        while True:
            when=wall()
            s=json.loads(g.STATE.read_bytes())
            if s['requested_khz']==2100000:break
            row=dict(when=when,thermal=s,wall=time.time(),request=int(g.REQ.read_bytes()),
                     ac=int(m.POWER.read_bytes()),panel=int(m.PANEL.read_bytes()),
                     C=int((m.HW/'temp7_input').read_bytes())/1000,high=m.freq('max'))
            verify_step(row,self.r.burst)
            need(row['panel']==self.r.panel and when-start<.085,'stock publication timeout')
            self.pending.append(row)
            time.sleep(.005)
    def sample(self,q,info):
        need(self.failure is None and self.thread.is_alive(),'thermal observer failed')
        if q['state'] not in REDUCED:
            if self.active is not None:
                need(info['profile']=='H' and q['state'] in ('ready','observing','work') and
                     wall()-self.active<5.6,'unfinished stock hold')
                self.active=None
            return
        proof=dict(when=wall(),thermal=json.loads(g.STATE.read_bytes()),
                   request=info['request_khz'],wall=time.time())
        q['observed_stock']=proof
        if self.pending:proof['in_flight']=self.pending
        if self.active is None:
            # More than one thermal check can arrive between two samples.
            # Use the first confirmed stock decision in the current window.
            candidates=[w for w in self.recent if 0<=proof['when']-w['when']<.32
                        and w['info']['state']=='work']
            need(candidates,'no observed thermal decision during the high request')
            w=candidates[0]
            proof['witness']=w
            confirm(w,q,self.r.obs[-5:],self.r.burst)
            self.active=w['when']
        check_stock(q,self.active)
