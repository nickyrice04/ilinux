"""Install or remove the isolated, automatic iLinux CPU policy. Authenticate only in Terminal."""
import argparse, hashlib, os, sys, subprocess as sp
from pathlib import Path

D = Path(__file__).resolve().parent
PIN = '16ae39d686b806824e378a6b48f3c5023c96a4a57c1fa7533be71ed12ea353a5'
ADDONS = tuple(Path('/etc/systemd/system')/path for path in (
    'ilinux-thermald.service.d/70-eyelinux-response.conf',
    'eyelinux-cpu.service.d/70-eyelinux-load.conf'))

def check_order(action):
    if action=='remove' and any(os.path.lexists(p) for p in ADDONS):
        raise SystemExit('Remove the response option first. Run python3 -I -B '+
                         str(D/'response/install.py')+' remove in a normal Terminal.')

def source(action):
    code = (D/'bootstrap.py').read_bytes()
    if hashlib.sha256(code).hexdigest()!=PIN:
        raise SystemExit('Setup changed. Do not install.')
    namespace = {}
    exec(compile(code,'<verified setup>','exec'),namespace)
    files = tuple((D/name).read_bytes() for name in ('governor.py','eyelinux-cpu.service'))
    if namespace['EXPECTED']!=tuple(hashlib.sha256(f).hexdigest() for f in files):
        raise SystemExit('Service changed. Do not install.')
    text = code.decode()+f'\nrun({action!r},{files!r})\n'
    compile(text,'<cpu installer>','exec')
    return text

def main():
    if os.getuid()!=1000 or os.geteuid()!=1000:
        raise SystemExit('Start as the normal local account.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['install','remove','check'])
    args = parser.parse_args()
    check_order(args.action)
    script = source('--'+args.action)
    if args.action!='remove':
        sys.path.insert(0,str(D))
        import governor as g
        g.platform()
        g.check(g.balanced(),'Select Balanced in Power Profiles first.')
        g.check(0<int(g.sensors().read_text())<70000,'hotspot check')
        g.health(g.json.loads(g.STATE.read_text()),g.time.time())
        sp.run(['/usr/bin/systemd-analyze','verify',D/'eyelinux-cpu.service'],check=True)
        sp.run(['/usr/bin/python3','-I','-S','-B',D/'test_policy.py'],check=True)
        if args.action=='check':
            print('Payload, service unit, thermal manager, power profile and sensors verified.')
            return
        g.check(g.AC.read_text().strip()=='1','Connect AC for setup.')
    if not sys.stdin.isatty() or 'NoNewPrivs:\t0' not in Path('/proc/self/status').read_text():
        raise SystemExit('Use your own normal Terminal for this one-time step.')
    print('One-time sudo for the CPU service. No sudoers or bootloader changes.',flush=True)
    sp.run(['/usr/bin/sudo','/usr/bin/python3','-I','-S','-B','-c',script],cwd='/',check=True)

if __name__=='__main__':
    try: main()
    except (OSError, RuntimeError, sp.SubprocessError) as e:
        raise SystemExit('Setup stopped. '+('See the preceding error.' if isinstance(e,sp.SubprocessError) else str(e)))

