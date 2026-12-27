"""Install two additive systemd overrides, or restore both original programs."""
from pathlib import Path
import hashlib,json,os,stat,subprocess,sys,time,signal

BASE = Path('/etc/systemd/system')
LIB = Path('/usr/local/lib')
CPUNAME = 'eyelinux-cpu.service'
THERM = 'ilinux-thermald.service'
HOT = BASE/(THERM+'.d')
CPU = BASE/(CPUNAME+'.d')
STATE = Path('/var/lib/eyelinux-response')
ENABLE = STATE/'active'
TARGETS = (LIB/'eyelinux-thermal-wake.py',LIB/'eyelinux-cpu-responsive.py',
           HOT/'70-eyelinux-response.conf',CPU/'70-eyelinux-load.conf')
PINS = ('67654a97d113f8afd8b07586cf452baa85074cd8007c838fad526ee138606843',
        '4f7784828fec4aeb494c561a2fcf9b859e8c5679957a04b1dd7586365d333323',
        '165896ceeba6f4d76a4ef0e5f62ac6246ed3d56a25e7305ea6673644f0e0f541',
        '6cc96da0f67c8a58a1f9c88ae1f490190408f3a89a9c09cf0f0b7f70d5b569bc')
ORIGINAL = {
    LIB/'ilinux/thermald':'e838d27ca5bfce5dbda20e6e0cd12d9fdfd300f5848f05045a1aa5f107805413',
    LIB/'eyelinux-cpu.py':'3a3f190663ec88369f2f9b7529330742e5a6b70e3b853cf79aa93a3ce613b2d3',
    BASE/THERM:'6c0df3f7aa8a6be16b89a4d37e09c10136dcde368e67d5a80ed27b4c566c9741',
    BASE/CPUNAME:'7eab44ecdb814476c0a211a37f10f9790d76ba8df1fff7da57621f62f82c56ff',
    Path('/etc/ilinux/thermal.json'):'0580dc93d14dc9d41c6d57a3466e52fd76938fe09397889b4150ec0d5c8c4b6d'}
ENV=dict(PATH='/usr/bin',LANG='C',SYSTEMD_PAGER='cat',SYSTEMD_COLORS='0')

def check(ok,msg):
    if not ok:raise RuntimeError(msg)

def digest(data):return hashlib.sha256(data).hexdigest()

def secure(folder):
    for p in (folder,*folder.parents):
        st=p.lstat()
        check(stat.S_ISDIR(st.st_mode) and st.st_uid==0 and not st.st_mode&0o022,'unexpected directory')

def verified(files):
    for p,pin in files.items():
        secure(p.parent)
        st=p.lstat()
        check(st.st_uid==0 and stat.S_ISREG(st.st_mode) and not st.st_mode&0o022 and
              digest(p.read_bytes())==pin,'unexpected installed component '+str(p))

def ctl(*args):
    return subprocess.run(['/usr/bin/systemctl',*args],check=True,cwd='/',env=ENV,
        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,text=True,timeout=35).stdout.strip()

def stock():
    managed=Path('/run/ilinux-cpu')
    now=json.loads((managed/'thermal.json').read_bytes())
    return ((managed/'request').read_bytes()==b'2100000\n' and now['requested_khz']==2100000 and
            1<now['die_c']<66 and -.5<time.time()-now['t']<2.5 and not now['fan_assist']['engaged']
            and now['fan_assist']['status']=='idle' and now['cap_khz']==1992000 and
            [int(Path(f'/sys/devices/system/cpu/cpufreq/policy{i}/scaling_max_freq').read_bytes())
             for i in (0,6,12)]==[1992000,1992000,1980000])

def reload_check(enabled):
    ctl('daemon-reload')
    before=time.time()
    ctl('restart',THERM)
    ctl('start',CPUNAME)
    time.sleep(1.4)
    # PartOf restarts the CPU requester after its provider. An explicit start
    # also covers recovery from a failed start during installation.
    for i,service in enumerate((THERM,CPUNAME)):
        check(ctl('is-active',service)=='active','service not active')
        start=ctl('show','-P','ExecStart',service)
        want=TARGETS[i] if enabled else (LIB/'ilinux/thermald',LIB/'eyelinux-cpu.py')[i]
        check(str(want) in start,'unexpected effective command')
    t=json.loads(Path('/run/ilinux-cpu/thermal.json').read_bytes())['t']
    check(t>before and stock(),'new telemetry or stock limits unconfirmed')
    check(json.loads(Path('/run/eyelinux-cpu/status').read_bytes())['state']=='stock selected','CPU service not ready')

def create(path,data,made,owner=0):
    fd=os.open(path,os.O_WRONLY|os.O_CLOEXEC|os.O_EXCL|os.O_CREAT|os.O_NOFOLLOW,0o644)
    made.append(path)
    with os.fdopen(fd,'wb') as out:
        out.write(data)
        out.flush()
        os.fchown(out.fileno(),owner,owner)
        os.fchmod(out.fileno(),0o644)
        os.fsync(out.fileno())

def install(files):
    check(tuple(digest(x)for x in files)==PINS,'unexpected payload')
    verified(ORIGINAL)
    for dir in (BASE,LIB,STATE.parent):secure(dir)
    check(not any(os.path.lexists(x) for x in (*TARGETS,HOT,CPU,STATE)), 'response already installed or occupied')
    check(not ctl('show','-P','DropInPaths',CPUNAME) and not ctl('show','-P','DropInPaths',THERM),
          'unexpected systemd overrides')
    check(stock(),'need stock and a cool system')
    dirs,made=[],[]
    changed=False
    try:
        for d in (HOT,CPU,STATE):
            d.mkdir(mode=0o755)
            dirs.append(d)
        create(ENABLE,b'0',made,1000)
        for p,data in zip(TARGETS,files):create(p,data,made)
        verified(dict(zip(TARGETS,PINS)))
        changed=True
        reload_check(True)
    except BaseException:
        for p in reversed(made):p.unlink(missing_ok=True)
        for d in reversed(dirs):d.rmdir()
        if changed:reload_check(False)
        raise

def remove():
    verified(dict(zip(TARGETS,PINS)))
    secure(STATE)
    check(stock(),'need stock limits first')
    for p in reversed(TARGETS):p.unlink()
    ENABLE.unlink(missing_ok=True)
    for d in (CPU,HOT,STATE):
        if not any(d.iterdir()):d.rmdir()
    reload_check(False)

def run(action,files):
    check(os.getuid()==os.geteuid()==0 and os.environ.get('SUDO_UID')=='1000' and
          sys.flags.isolated and sys.flags.no_site,'use the local installer')
    os.chdir('/')
    os.umask(0o022)
    # Finish the short restart or recovery even if the terminal goes away.
    for sig in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM):
        signal.signal(sig,signal.SIG_IGN)
    if action=='install':
        install(files)
        print('Response option installed. Two services active, original limits verified.')
    elif action=='remove':
        remove()
        print('Original programs active with stock limits.')
    else:raise SystemExit(2)

