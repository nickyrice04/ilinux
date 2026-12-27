"""One-time optional low-latency CPU transition test or removal."""
import argparse,os,sys,hashlib,subprocess as sp,tempfile,time
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D),str(D.parent)]
import build
import control
PIN='7f0bbb9655273e1f8b33393547f18380d914eefed3614d4629be690c01e9ab1b'

def payload(action):
    data=(D/'bootstrap.py').read_bytes()
    if hashlib.sha256(data).hexdigest()!=PIN:raise RuntimeError('unexpected installer')
    setup={}
    exec(compile(data,'<verified setup>','exec'),setup)
    files=()
    if action!='remove':
        files=(build.render().encode(),build.smart().encode(),
               (D/'70-eyelinux-response.conf').read_bytes(),(D/'70-eyelinux-load.conf').read_bytes())
        if tuple(setup['digest'](x) for x in files)!=setup['PINS']:raise RuntimeError('payload changed')
        setup['verified'](setup['ORIGINAL'])
        with tempfile.TemporaryDirectory() as tmp:
            units=[]
            for service,addon in zip((setup['THERM'],setup['CPUNAME']),files[2:]):
                dest=Path(tmp)/service
                dest.write_bytes((setup['BASE']/service).read_bytes()+b'\n'+addon)
                units.append(dest)
            sp.run(['/usr/bin/systemd-analyze','verify',*units],check=True)
    text=data.decode()+f'\nrun({action!r},{files!r})\n'
    compile(text,'<wake option>','exec')
    return text,setup['stock']

def main():
    if os.getuid()!=1000 or os.geteuid()!=1000:
        raise SystemExit('Run as the normal local user.')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['install','check','remove'])
    a=p.parse_args()
    if a.action=='remove' and any(os.path.lexists(p) for p in (
        '/etc/systemd/system/eyelinux-cpu.service.d/80-eyelinux-light.conf',
        '/etc/systemd/system/ilinux-thermald.service.d/80-eyelinux-thermal.conf')):
        raise SystemExit('Remove the optional single-thread override first. Run python3 -I -B '+
                         str(D.parent/'light/install.py')+' remove in a normal Terminal.')
    text,stock=payload(a.action)
    if a.action!='remove':
        sp.run(['/usr/bin/python3','-I','-S','-B',D/'tests.py'],check=True)
    if a.action=='check':
        print('Both unit definitions, payload and installed originals verified.')
        return
    if not sys.stdin.isatty() or 'NoNewPrivs:\t0' not in Path('/proc/self/status').read_text():
        raise SystemExit('Use the normal desktop Terminal.')
    if int(control.AC.read_text())!=1:raise SystemExit('Connect AC.')
    from trial import lease
    with lease():
        before=control.selection()
        control.select('stock')
        try:
            deadline=time.monotonic()+12
            while not stock():
                if time.monotonic()>deadline:raise RuntimeError('no stable stock state')
                time.sleep(.15)
            print('Authenticating to restart the thermal and CPU services. Their original files stay intact.',flush=True)
            sp.run(['/usr/bin/sudo','/usr/bin/python3','-I','-S','-B','-c',text],cwd='/',check=True)
        except BaseException:
            print('Check systemctl status ilinux-thermald eyelinux-cpu and ilinux-cpu status.',file=sys.stderr)
            raise
        else:
            if a.action=='remove' and before in ('adaptive','efficient'):before='auto'
            control.select(before)
            control.show()

if __name__=='__main__':
    try:main()
    except (RuntimeError,OSError,sp.SubprocessError) as exc:
        raise SystemExit('Setup stopped. '+('See the preceding error.' if isinstance(exc,sp.SubprocessError) else str(exc)))
