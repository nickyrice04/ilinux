"""Install or remove the optional brief, single-thread AC tests. Off at setup."""
import argparse,sys,os,time,tempfile,subprocess as sp,hashlib,types
from contextlib import contextmanager,ExitStack
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
from light import build
import control
ROOT_PIN='8b61b0ec3890d23fe2bb4b417b0a4aa19137b1fd5a3338aa5bfe68e7109f0cd8'
BASE_PIN='7f0bbb9655273e1f8b33393547f18380d914eefed3614d4629be690c01e9ab1b'

def checked(path,pin):
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=pin:raise RuntimeError('setup source changed')
    return data.decode('utf8')

def setup():
    old=checked(D.parent/'response/bootstrap.py',BASE_PIN)
    text=(old[:old.index('def reload_check(')]+old[old.index('def create('):old.index('def install(')]+
          checked(D/'setup.py',ROOT_PIN))
    ns=types.ModuleType('light_setup')
    exec(compile(text,'<isolated setup>','exec'),ns.__dict__)
    return ns,text

def payload(action):
    ns,text=setup()
    files=()
    if action!='remove':
        files=build.assemble()
        ns.check(tuple(ns.digest(x) for x in files)==ns.PINS,'unexpected payload')
        ns.verified(ns.ORIGINAL)
        with tempfile.TemporaryDirectory() as tmp:
            units=[]
            for i,unit in enumerate((ns.THERM,ns.CPUNAME)):
                path=Path(tmp)/unit
                path.write_bytes(b'\n'.join(((ns.BASE/unit).read_bytes(),ns.PRIOR[i+2].read_bytes(),files[i+2])))
                units.append(path)
            sp.run(['/usr/bin/systemd-analyze','verify',*units],check=True)
    code=text+f'\nrun({action!r},{files!r})\n'
    compile(code,'<single-thread installer>','exec')
    return ns,code

@contextmanager
def available(acquire,seconds=600):
    """A measurement may be in progress when the owner opens a Terminal."""
    deadline=time.monotonic()+seconds
    announced=False
    with ExitStack() as active:
        while True:
            try:
                active.enter_context(acquire())
                break
            except BlockingIOError:
                if time.monotonic()>=deadline:
                    raise RuntimeError('the measurement or local model is still busy. No changes made.')
                if not announced:
                    print('Waiting for the active local test or model to finish before setup. Ctrl+C cancels.',flush=True)
                    announced=True
                time.sleep(.25)
        yield

def main():
    if os.getuid()!=1000 or os.geteuid()!=1000:raise SystemExit('Start as the normal local account.')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['check','install','remove'])
    args=p.parse_args()
    ns,text=payload(args.action)
    if args.action!='remove':
        sp.run(['/usr/bin/python3','-I','-S','-B',D/'tests.py'],check=True)
    if args.action=='check':
        if control.TIMING.exists():
            from cadence import install as option
            option.checked()
        else:
            ns.layout(ns.ENABLE.exists())
        print('Single-thread gates, power limits, stock rollback, base files and unit verification passed.')
        return
    if control.TIMING.exists():
        raise SystemExit('Remove the timing overlay first with python3 -I -B '+str(D.parent/'cadence/install.py')+' remove')
    if not sys.stdin.isatty() or 'NoNewPrivs:\t0' not in Path('/proc/self/status').read_text():
        raise SystemExit('Use the normal desktop Terminal.')
    import governor
    from trial import lease
    ns.check(int(control.AC.read_text())==1,'connect AC')
    if args.action=='install':
        governor.platform()
        ns.check(governor.balanced() and control.WAKE.read_bytes()==b'1','balanced and response required')
    with available(lease):
        ns.check(int(control.AC.read_text())==1,'connect AC')
        before=control.selection()
        control.select('stock')
        try:
            deadline=time.monotonic()+22
            while not ns.stock():
                if time.monotonic()>deadline:raise RuntimeError('wait for a cool, steady machine')
                time.sleep(.16)
            print('One sudo authentication for two reversible service overrides. Nothing added to sudoers.',flush=True)
            sp.run(['/usr/bin/sudo','/usr/bin/python3','-I','-S','-B','-c',text],cwd='/',check=True)
        finally:
            if ns.stock():control.select(before)
            control.show()
if __name__=='__main__':
    try:main()
    except (RuntimeError,OSError,sp.SubprocessError) as e:
        raise SystemExit('Setup stopped. '+('Check the preceding message.'if isinstance(e,sp.SubprocessError) else str(e)))
