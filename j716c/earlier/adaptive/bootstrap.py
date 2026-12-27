"""One-time isolated installer. No home directory or imports from the project as root."""
import hashlib, json, os, stat, subprocess, sys, time
from pathlib import Path

NAME = 'eyelinux-cpu.service'
UNIT = Path('/etc/systemd/system')/NAME
SERVICE = Path('/usr/local/lib/eyelinux-cpu.py')
CONFIG = Path('/var/lib/eyelinux-cpu')
MODE = CONFIG/'mode'
INHIBIT = CONFIG/'inhibit'
STATUS = Path('/run/eyelinux-cpu/status')
EXPECTED = (
    '3a3f190663ec88369f2f9b7529330742e5a6b70e3b853cf79aa93a3ce613b2d3',
    '7eab44ecdb814476c0a211a37f10f9790d76ba8df1fff7da57621f62f82c56ff')
ENV = dict(PATH='/usr/bin',LANG='C',SYSTEMD_PAGER='cat',SYSTEMD_COLORS='0')

def check(ok, reason):
    if not ok:
        raise RuntimeError(reason)

def locked_dir(path):
    for item in (path,*path.parents):
        m = item.lstat()
        check(stat.S_ISDIR(m.st_mode) and m.st_uid==0 and not m.st_mode&0o022, 'unsafe destination')

def system(*args,strict=True):
    return subprocess.run(['/usr/bin/systemctl',*args],env=ENV,cwd='/',stdin=subprocess.DEVNULL,
                          check=strict,timeout=35)

def stock():
    caps = [int(Path('/sys/devices/system/cpu/cpufreq',f'policy{i}','scaling_max_freq').read_text())
            for i in (0,6,12)]
    return (caps==[1992000,1992000,1980000] and
            Path('/run/ilinux-cpu/request').read_bytes()==b'2100000\n' and
            json.loads(Path('/run/ilinux-cpu/thermal.json').read_bytes())['requested_khz']==2100000)

def restored():
    for i in range(30):
        if stock(): return
        time.sleep(.2)
    raise RuntimeError('Stock unconfirmed. Use sudo ilinux-cpu safe and inspect ilinux-cpu status.')

def create(path, data, tracked, owner=0):
    fd = os.open(path,os.O_CREAT|os.O_WRONLY|os.O_EXCL|os.O_NOFOLLOW,0o644)
    tracked.append(path)
    with os.fdopen(fd,'wb') as f:
        f.write(data)
        f.flush()
        os.fchown(f.fileno(),owner,owner)
        os.fchmod(f.fileno(),0o644)
        os.fsync(f.fileno())

def verify():
    locked_dir(CONFIG)
    for path,digest in zip((SERVICE,UNIT),EXPECTED):
        m=path.lstat()
        check(stat.S_ISREG(m.st_mode) and m.st_uid==0 and m.st_nlink==1 and not m.st_mode&0o022 and
              hashlib.sha256(path.read_bytes()).hexdigest()==digest,'installed file changed')

def install(payload):
    check(tuple(hashlib.sha256(data).hexdigest() for data in payload)==EXPECTED,'payload mismatch')
    check(all(not os.path.lexists(f) for f in (CONFIG,UNIT,SERVICE,Path(str(UNIT)+'.d'),
              UNIT.parent/'multi-user.target.wants'/NAME)),'already installed or unexpected file')
    check(stock(),'start with the original limits')
    for name in ('ilinux-thermald.service','ilinux-cpu-ceiling.service'):
        system('is-active','--quiet',name)
    made = []
    attempted = False
    CONFIG.mkdir(mode=0o755)
    try:
        create(SERVICE,payload[0],made)
        create(UNIT,payload[1],made)
        create(INHIBIT,b'',made)
        create(MODE,b'S',made,1000)
        verify()
        system('daemon-reload')
        attempted = True
        system('start',NAME)
        check(json.loads(STATUS.read_text())['state']=='stock selected','service not ready')
        system('restart',NAME)
        system('is-active','--quiet',NAME)
        check(json.loads(STATUS.read_text())['state']=='stock selected','restart failed')
        restored()
        system('enable',NAME)
        system('is-enabled','--quiet',NAME)
        print('Installed and enabled. Startup, restart and stock limits verified. Ready for testing.')
    except BaseException:
        if attempted:
            system('disable','--now',NAME,strict=False)
            check(system('is-active','--quiet',NAME,strict=False).returncode!=0,
                  'Cannot verify stop. Check systemctl status eyelinux-cpu.')
        for path in reversed(made):
            path.unlink(missing_ok=True)
        CONFIG.rmdir()
        system('daemon-reload',strict=False)
        restored()
        raise

def remove():
    verify()
    system('disable','--now',NAME)
    restored()
    for p in (MODE,INHIBIT,UNIT,SERVICE):
        p.unlink(missing_ok=True)
    CONFIG.rmdir()
    system('daemon-reload')
    print('Removed the automatic service. Stock limits verified.')

def run(action, payload):
    check(os.getuid()==os.geteuid()==0 and os.environ.get('SUDO_UID')=='1000' and
          sys.flags.isolated and sys.flags.no_site,'installer must run through the local user setup')
    os.umask(0o022)
    os.chdir('/')
    for d in (UNIT.parent,SERVICE.parent,CONFIG.parent):
        locked_dir(d)
    if action=='--install':
        install(payload)
    elif action=='--remove':
        remove()
    else:
        raise SystemExit(2)

