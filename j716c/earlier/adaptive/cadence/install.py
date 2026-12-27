"""One optional systemd drop-in for the CPU requester only. Starts switched off."""
import argparse,os,time,types,sys,tempfile,subprocess as sp
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
from light import install as light
from cadence import build
import control as c
PIN='0e93f1505927319d6b31ca2d32abe1ce5d90dc82b8b5851df416d88f7c34b788'

def setup():
    _,code=light.setup()
    text=code[:code.index('def layout(')]+light.checked(D/'setup.py',PIN)
    ns=types.ModuleType('timing_setup')
    exec(compile(text,'<CPU timing setup>','exec'),ns.__dict__)
    return ns,text
def payload(action):
    ns,text=setup()
    files=()
    if action!='remove':
        files=build.assemble()
        ns.check(tuple(ns.digest(x)for x in files)==ns.PINS,'unexpected timing build')
        ns.verified(ns.ORIGINAL)
        with tempfile.TemporaryDirectory()as d:
            path=Path(d)/ns.CPUNAME
            path.write_bytes(b'\n'.join([p.read_bytes()for p in
                        (ns.BASE/ns.CPUNAME,ns.PRIOR[3],ns.OLD[3])]+[files[1]]))
            sp.run(['/usr/bin/systemd-analyze','verify',path],check=True)
    data=text+f'\nrun({action!r},{files!r})\n'
    compile(data,'<isolated installer>','exec')
    return ns,data
def checked():
    ns,_=setup()
    ns.layout(True)
    ns.check(all(p.read_bytes()==data for p,data in zip(ns.TARGETS,build.assemble(),strict=True)),
             'emitted requester differs')
    return ns
def main():
    if os.getuid()!=os.geteuid() or os.getuid()!=1000:raise SystemExit('Run as the desktop user.')
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('action',choices=('check','install','remove'))
    args=a.parse_args()
    ns,data=payload(args.action)
    if args.action!='remove':
        sp.run(['/usr/bin/python3','-I','-S','-B',D/'tests.py'],check=True)
    if args.action=='check':
        ns.layout(ns.ENABLE.exists())
        print('Timing tests, source hashes, rollback, base installation and unit verified.')
        return
    if not sys.stdin.isatty() or 'NoNewPrivs:\t0' not in Path('/proc/self/status').read_text():
        raise SystemExit('Use the normal desktop Terminal.')
    from trial import lease
    import governor
    with light.available(lease,seconds=1300):
        governor.platform()
        ns.layout(args.action=='remove')
        ns.check(int(c.AC.read_bytes())==1,'AC required')
        if args.action=='install':
            ns.check(c.single()==3696 and governor.balanced() and c.WAKE.read_bytes()==b'1',
                     'check CPU settings before setup')
        before=c.selection()
        stamp=c.select('stock')
        try:
            deadline=time.monotonic()+25
            while not ns.stock():
                ns.check(time.monotonic()<deadline,'could not confirm original limits')
                time.sleep(.2)
            print('One sudo authentication for the CPU requester. No sudo permission changes.',flush=True)
            sp.run(['/usr/bin/sudo','/usr/bin/python3','-I','-S','-B','-c',data],cwd='/',check=True)
        finally:
            if c.MODE.stat().st_mtime_ns==stamp and ns.stock():c.select(before)
            c.show()
if __name__=='__main__':
    try:main()
    except (RuntimeError,ValueError,sp.SubprocessError,OSError) as ex:
        msg='Check the preceding message.'if isinstance(ex,sp.SubprocessError) else str(ex)
        raise SystemExit('Setup stopped. '+msg)
