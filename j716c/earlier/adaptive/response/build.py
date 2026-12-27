"""Generate an auditable copy with the same board manager and one changed wait."""
from pathlib import Path
import hashlib
import difflib

BASE = Path('/usr/local/lib/ilinux/thermald')
DIGEST = 'e838d27ca5bfce5dbda20e6e0cd12d9fdfd300f5848f05045a1aa5f107805413'
DIR=Path(__file__).resolve().parent
ORIGINAL = '        time.sleep(1.0)\n'
NEW = '''        ey_wake.before_next(REQUEST, requested, cap, t,
            cfg==DEFAULTS and not assist.engaged and assist.status=='idle' and
            not any(events.get(k) for k in ('sensor-lost','down','hard')) and
            time.monotonic()>=hold_until)
'''
CALL = 'if __name__ == "__main__":\n'
def render():
    vendor = BASE.read_bytes()
    if hashlib.sha256(vendor).hexdigest()!=DIGEST:raise RuntimeError('different iLinux build')
    src = vendor.decode()
    if src.count(ORIGINAL)!=1 or src.count(CALL)!=1:raise RuntimeError('different control loop')
    extra = (DIR/'wake.py').read_text()
    result = src.replace(ORIGINAL,NEW).replace(CALL,extra+'\n\n'+CALL+'    ey_original()\n')
    compile(result,'thermal-with-wakeup','exec')
    return result

def smart():
    # The same cutoff, watchdog, power and telemetry checks, with two new load curves.
    base=(DIR.parent/'governor.py').read_bytes()
    if hashlib.sha256(base).hexdigest()!='3a3f190663ec88369f2f9b7529330742e5a6b70e3b853cf79aa93a3ce613b2d3':
        raise RuntimeError('different CPU service')
    text=base.decode()
    text=text.replace("b'L': (BASE,1644,False)}", """b'L': (BASE,1644,False),
         b'H': (2964,BASE,False), b'J': (2964,BASE,False)}""")
    text=text.replace('        self.stage = 0\n\n    def choose',
        '        self.stage = self.parallel = self.hold = 0\n\n    def choose')
    text=text.replace('        # One strong sample', '''        if mode in (b'H',b'J'):
            # Treat a short burst like light work. After three parallel samples use the
            # measured all-core limit, retaining it through up to a second of lighter work.
            self.parallel = min(3,self.parallel+1) if busy>=4 else 0
            self.hold = 10 if self.parallel==3 else max(0,self.hold-1)
            if self.hold:
                fast = 2652 if mode==b'H' else 2304
        # One strong sample''')
    text=text.replace("code in (b'A',b'E',b'F')","code in (b'A',b'E',b'F',b'H',b'J')")
    text=text.replace('            self.policy.confirm = 0', '''            self.policy.confirm = self.policy.parallel = 0
            self.policy.hold = max(0,self.policy.hold-1)''')
    text=text.replace('            time.sleep(max(.01,start+delay-CLOCK()))',"""            if code in ('H','J') and delay==.2:
                delay = .10
            time.sleep(max(.01,start+delay-CLOCK()))""")
    compile(text,'cpu-with-load-curves','exec')
    return text

if __name__=='__main__':
    out=render()
    print('New copy SHA256',hashlib.sha256(out.encode()).hexdigest())
    patch=difflib.unified_diff(BASE.read_text().splitlines(True),out.splitlines(True),
             fromfile=str(BASE),tofile='/usr/local/lib/eyelinux-thermal-wake.py')
    (DIR/'response.diff').write_text(''.join(patch))
    cpu=smart()
    print('CPU copy SHA256',hashlib.sha256(cpu.encode()).hexdigest())
    patch=difflib.unified_diff((DIR.parent/'governor.py').read_text().splitlines(True),
        cpu.splitlines(True),fromfile='/usr/local/lib/eyelinux-cpu.py',
        tofile='/usr/local/lib/eyelinux-cpu-responsive.py')
    (DIR/'cpu.diff').write_text(''.join(patch))
