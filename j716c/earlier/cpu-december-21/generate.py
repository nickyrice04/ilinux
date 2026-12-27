"""Produce a standalone, diffable test image for the exact running requester."""
from pathlib import Path
import hashlib, difflib, os
ROOT=Path(__file__).resolve().parent
BASE=Path('/usr/local/lib/eyelinux-cpu-cadence.py')
PIN='d55eb09cd1b627722d47ac4661cdbdd9ec0808d06fe723424066dc094ff0b2f3'
def source():
    data=BASE.read_bytes()
    if hashlib.sha256(data).hexdigest()!=PIN:raise RuntimeError('unknown requester')
    return data.decode()
def image():
    s=source()
    def patch(old,new):
        nonlocal s
        if s.count(old)!=1:raise ValueError(old)
        s=s.replace(old,new)
    patch('class Light:',(ROOT/'reserve.py').read_text()+'\nclass Light:')
    patch('        self.light = Light()', '        self.light = Light()\n        self.reserve = Reserve()')
    patch('            if not 0<=now-self.start<self.span:', '''            allowance=self.span
            if (allowance==2.1 and level==3696 and now-self.start>=allowance and reserve_active()
                    and Reserve.single(now-self.start,busy,top,temperature,light_budget(hot))):
                allowance=4.9
            if not 0<=now-self.start<allowance:''')
    patch("            if target==2964 and code==b'H':", """            if (code==b'H' and timing==b'2' and target==2652 and self.policy.hold
                    and self.policy.stage==0 and self.policy.busy and reserve_active()):
                # A parallel request here uses exactly the normal work-profile
                # level. It must never enter the single-thread allowance.
                cool=max(temperature,raw)
                clear=(light_control(LIGHT_WAKE)==b'1' and
                       all(int((p/'scaling_min_freq').read_bytes())==300000 for p in POL))
                if self.reserve.parallel(CLOCK(),busy,cool,light_budget(self.hot),clear):
                    target=2964
            if target==2964 and code==b'H':""")
    compile(s,str(ROOT/'candidate.py'),'exec')
    return s
if __name__=='__main__':
    os.umask(0o077)
    text=image()
    (ROOT/'candidate.py').write_text(text)
    (ROOT/'candidate.diff').write_text(''.join(difflib.unified_diff(source().splitlines(True),
        text.splitlines(True),fromfile=BASE.name,tofile='candidate.py')))
    print(hashlib.sha256(text.encode()).hexdigest())
