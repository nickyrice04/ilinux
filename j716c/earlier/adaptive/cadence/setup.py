# Appended to the fixed installer primitives for the light-thread option.
# There is no caller-supplied path, command or payload accepted without a digest.
ORIGINAL.update(dict(zip(TARGETS,PINS)))
ORIGINAL[Path('/usr/local/bin/ilinux-cpu')]='4e30c8d5a4fa25f48cf8137835c9be6683df750ce80735efcdfa0dc40e0908fe'
OLD=TARGETS
LIGHTDIR=STATE
STATE=Path('/var/lib/eyelinux-cadence')
ENABLE=STATE/'active'
TARGETS=(LIB/'eyelinux-cpu-cadence.py',CPU/'90-eyelinux-cadence.conf')
PINS=('d55eb09cd1b627722d47ac4661cdbdd9ec0808d06fe723424066dc094ff0b2f3',
      'e6541880eb60545245180b5eaad4b214cb31e610cdf7825089ea7ceaf9b262bc')

def layout(on):
    verified(ORIGINAL)
    for p in (CPU,HOT,LIB,STATE.parent,PREVIOUS_STATE,LIGHTDIR):secure(p)
    if on:
        secure(STATE)
        verified(dict(zip(TARGETS,PINS)))
        st=ENABLE.lstat()
        check(set(STATE.iterdir())=={ENABLE} and stat.S_ISREG(st.st_mode) and
              st.st_uid==1000 and st.st_nlink==1 and st.st_size==1 and not st.st_mode&0o022,
              'unexpected timing state')
    else:
        check(not any(os.path.lexists(p)for p in (STATE,*TARGETS)),'existing timing setup')
    for i,unit in enumerate((THERM,CPUNAME)):
        wanted=[str(PRIOR[2+i]),str(OLD[2+i])]
        if i and on:wanted.append(str(TARGETS[1]))
        check(ctl('show','-P','DropInPaths',unit).split()==wanted,'unexpected unit options')

def restart_check(on,pid):
    ctl('daemon-reload')
    layout(on)
    ctl('restart',CPUNAME)
    time.sleep(1.25)
    check(ctl('is-active',CPUNAME)=='active' and ctl('is-active',THERM)=='active' and
          ctl('show','-P','MainPID',THERM)==pid and int(pid)>1,'manager changed')
    image=str(TARGETS[0] if on else OLD[1])
    for action in ('ExecStart','ExecStopPost'):
        check(image in ctl('show','-P',action,CPUNAME),'unexpected requester or cleanup')
    check(stock() and json.loads(Path('/run/eyelinux-cpu/status').read_bytes())['state']=='stock selected',
          'stock not confirmed')

def add(files):
    check(tuple(digest(x)for x in files)==PINS,'wrong payload')
    layout(False)
    pid=ctl('show','-P','MainPID',THERM)
    check(stock() and int(pid)>1,'select stock before setup')
    made=[]
    restarted=False
    STATE.mkdir(mode=0o755)
    try:
        create(ENABLE,b'0',made,1000)
        for p,data in zip(TARGETS,files,strict=True):create(p,data,made)
        verified(dict(zip(TARGETS,PINS)))
        restarted=True
        restart_check(True,pid)
    except BaseException:
        for p in reversed(made):p.unlink(missing_ok=True)
        STATE.rmdir()
        if restarted:restart_check(False,pid)
        raise

def remove():
    layout(True)
    pid=ctl('show','-P','MainPID',THERM)
    check(stock() and int(pid)>1,'select stock before removal')
    saved=[(p,p.read_bytes())for p in TARGETS]
    check(tuple(digest(f) for p,f in saved)==PINS,'changed files')
    try:
        for p in reversed(TARGETS):p.unlink()
        ENABLE.unlink()
        STATE.rmdir()
        restart_check(False,pid)
    except BaseException:
        made=[]
        if not STATE.exists():STATE.mkdir(mode=0o755)
        if not os.path.lexists(ENABLE):create(ENABLE,b'0',made,1000)
        for p,data in saved:
            if not os.path.lexists(p):create(p,data,made)
        restart_check(True,pid)
        raise

def run(action,files):
    check(os.getuid()==os.geteuid()==0 and os.environ.get('SUDO_UID')=='1000' and
          sys.flags.isolated and sys.flags.no_site and os.uname().release=='7.3.0-1-58-ARCH'
          and b'apple,j716c' in Path('/proc/device-tree/compatible').read_bytes().split(b'\0'),
          'use the local installer on J716c')
    os.chdir('/')
    os.umask(0o022)
    for sig in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM):signal.signal(sig,signal.SIG_IGN)
    check(Path('/sys/class/power_supply/macsmc-ac/online').read_bytes().strip()==b'1','AC required')
    if action=='install':
        add(files)
        print('Timing option installed and off. Only the CPU requester restarted.')
    elif action=='remove':
        remove()
        print('Timing option removed. Original requester restored.')
    else:raise SystemExit(2)
