"""Generate a requester-only option from the installed, pinned single-thread controller."""
from pathlib import Path
import sys,hashlib,difflib
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
from light import build,install
def original():
    setup,_=install.setup()
    files=build.assemble()
    setup.check(tuple(setup.digest(f) for f in files)==setup.PINS,'light build changed')
    return files[1].decode()
def assemble():
    text=original()
    sub=build.sub
    text=sub(text,'class Governor:',(D/'early.py').read_text()+'\nclass Governor:')
    text=sub(text,'        self.start=None\n        self.until=0','        self.start=None\n        self.until=0\n        self.span=7.\n        self.maximum=4608')
    text=sub(text,'if not level or light_control(LIGHT_WAKE)!=','if not level or level>self.maximum or light_control(LIGHT_WAKE)!=')
    text=sub(text,'if not 0<=now-self.start<7.:','if not 0<=now-self.start<self.span:')
    text=sub(text,'        busy, top = utilization(old,self.prev)',"""        busy, top = utilization(old,self.prev)
        timing = cadence() if code==b'H' and (busy>=.70 or self.token[0]>BASE*1000) else b'0'
        self.light.span = 2.1 if timing==b'2' else 7.
        self.light.maximum = 3696 if timing!=b'0' else 4608
        early = timing!=b'0' and .89<=busy<1.85 and top>=.65""")
    text=sub(text,'        if self.token[0]==BASE*1000 and not self.policy.busy',
                  '        if not early and self.token[0]==BASE*1000 and not self.policy.busy')
    text=sub(text,'        target = self.policy.choose(code,busy,top,pinned(),temperature)',"""        target = self.policy.choose(code,busy,top,pinned(),temperature)
        if (target==BASE and early and not self.policy.stage and not self.policy.hold
                and not self.policy.busy and self.token[0]<=2964000):
            target=early_step(self.token,self.hot,temperature)""")
    compile(text,'<cadence option>','exec')
    return text.encode(),(D/'90-eyelinux-cadence.conf').read_bytes()
if __name__=='__main__':
    files=assemble()
    print(tuple(hashlib.sha256(k).hexdigest() for k in files))
    (D/'requester.diff').write_text(''.join(difflib.unified_diff(original().splitlines(True),
          files[0].decode().splitlines(True),fromfile='eyelinux-cpu-light.py',tofile='eyelinux-cpu-cadence.py')))
