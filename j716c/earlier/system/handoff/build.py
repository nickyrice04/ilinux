"""Generate a reviewable opt-in change. Never write into the installed DSH tree."""
import difflib
import hashlib
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
LEASE='reuse/session_lock.py'
ENGINE='parity/src/dsh_engine.py'
PINS={LEASE:'00074cda4a60de22ab0a04cdedb8b25745c581fdb984c28e234c4d2f32bdc457',
      ENGINE:'c8a31d9fb60f2227b5a3d93781e21132211d474e2ad9a2417bdd1de974db732b'}

def get(name,base=ROOT):
    data=(base/name).read_bytes()
    if hashlib.sha256(data).hexdigest()!=PINS[name]:
        raise ValueError('base changed')
    return data.decode('utf-8')

def subst(s,old,new):
    if s.count(old)!=1:raise ValueError('expected one '+old[:25])
    return s.replace(old,new)

def make():
    old=get(LEASE)
    text=subst(old,'def acquire(path=LOCK):','def acquire(path=LOCK, *, handoff=None):')
    text=subst(text,'lease.pause = inhibit()',
               'lease.pause = inhibit() if handoff is None else handoff.inhibit()')
    text=text.rstrip()+'\n\n\n'+(HERE/'observed.py').read_text()
    source=get(ENGINE)
    engine=subst(source, '    def run(self):\n        try:\n            while not self.halt.is_set():',
                        '    def run(self):\n        self.handoff=session_lock.Handoff()\n        try:\n            while not self.halt.is_set():')
    engine=subst(engine,'                except queue.Empty:\n                    if self.child',
                 '                except queue.Empty:\n                    self.handoff.drain()\n                    if self.child')
    engine=subst(engine,'        finally:\n            self.clear()\n            self.halt.set()',
                        '        finally:\n            self.handoff.close()\n            self.clear()\n            self.halt.set()')
    engine=subst(engine,'self.lease=session_lock.acquire()','self.lease=session_lock.acquire(handoff=self.handoff)')
    engine=subst(engine,'self.lease.pause=session_lock.inhibit()','self.lease.pause=self.handoff.inhibit()')
    return {LEASE:(old,text),ENGINE:(source,engine)}

def patch():
    parts=[]
    for k,(before,after) in make().items():
        compile(after,k,'exec')
        parts.extend(difflib.unified_diff(before.splitlines(True),after.splitlines(True),'a/'+k,'b/'+k))
    return ''.join(parts)

if __name__=='__main__':
    if sys.argv[1:]==['--check']:
        if patch()!=(HERE/'handoff.patch').read_text():raise SystemExit('patch changed')
        print('candidate rebuild identical')
    elif sys.argv[1:]==['--print']:
        print(patch(),end='')
    else:raise SystemExit('Use --print to emit the patch or --check to verify')
