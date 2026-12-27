# Follows the pinned, read-only setup primitives and stock check from response/bootstrap.py.
ORIGINAL.update(dict(zip(TARGETS,PINS)))
PRIOR=TARGETS
PREVIOUS_STATE=STATE
PREVIOUS_SWITCH=ENABLE
STATE=Path('/var/lib/eyelinux-light')
ENABLE=STATE/'level'
TARGETS=(LIB/'eyelinux-thermal-light.py',LIB/'eyelinux-cpu-light.py',
         HOT/'80-eyelinux-thermal.conf',CPU/'80-eyelinux-light.conf')
PINS=('4d125f5dad58f0854607dac3d1f59acdfcdeafa468b01efc0625041530fbecae',
      '9c0aaa824d0d32e0ee4d3aae651fd755d8241eee7ce8465783ced39503703959',
      'a302eeb9a96f1b876f9a830d877531800b2b0269d4b610a4c236a142e95e8cba',
      '0633c202a5e16d9c692a9d294257a084595a34e752c6993ab0c277f70a792492')

def layout(enabled):
    verified(ORIGINAL)
    for folder in [HOT,CPU,LIB,STATE.parent,PREVIOUS_STATE]:secure(folder)
    if enabled:
        secure(STATE)
        verified(dict(zip(TARGETS,PINS)))
    else:
        check(not any(os.path.lexists(p)for p in (*TARGETS,STATE)),'existing overlay or unexpected file')
    for i,unit in enumerate((THERM,CPUNAME)):
        expected=[str(PRIOR[2+i])]
        if enabled:expected.append(str(TARGETS[2+i]))
        check(ctl('show','-P','DropInPaths',unit).split()==expected,'unexpected service overrides')

def restart_check(enabled):
    ctl('daemon-reload')
    layout(enabled)
    when=time.time()
    ctl('restart',THERM)
    ctl('start',CPUNAME)
    time.sleep(1.5)
    files=TARGETS if enabled else PRIOR
    for i,unit in enumerate((THERM,CPUNAME)):
        check(ctl('is-active',unit)=='active','inactive service')
        check(str(files[i]) in ctl('show','-P','ExecStart',unit),'wrong program')
    cleanup=files[1] if enabled else LIB/'eyelinux-cpu.py'
    check(str(cleanup) in ctl('show','-P','ExecStopPost',CPUNAME),'different rollback program')
    check(stock() and json.loads(Path('/run/ilinux-cpu/thermal.json').read_bytes())['t']>when,
          'original limits or service heartbeat missing')
    check(json.loads(Path('/run/eyelinux-cpu/status').read_bytes())['state']=='stock selected',
          'waiting for stock policy')

def add(files):
    check(tuple(digest(x) for x in files)==PINS,'unverified files')
    layout(False)
    check(stock(),'select stock before installation')
    made=[]
    STATE.mkdir(mode=0o755)
    restart=False
    try:
        create(ENABLE,b'0',made,1000)
        for p,data in zip(TARGETS,files):create(p,data,made)
        verified(dict(zip(TARGETS,PINS)))
        restart=True
        restart_check(True)
    except BaseException:
        for path in reversed(made):path.unlink(missing_ok=True)
        STATE.rmdir()
        if restart:restart_check(False)
        raise

def remove():
    layout(True)
    check(stock(),'original CPU limits required')
    saved=[(p,p.read_bytes())for p in TARGETS]
    check(set(STATE.iterdir())<={ENABLE},'unexpected local state')
    try:
        for path in reversed(TARGETS):path.unlink()
        ENABLE.unlink(missing_ok=True)
        STATE.rmdir()
        restart_check(False)
    except BaseException:
        made=[]
        if not STATE.exists():STATE.mkdir(mode=0o755)
        if not os.path.lexists(ENABLE):create(ENABLE,b'0',made,1000)
        for path,data in saved:
            if not path.exists():create(path,data,made)
        restart_check(True)
        raise

def run(action,files):
    check(os.getuid()==os.geteuid()==0 and os.environ.get('SUDO_UID')=='1000' and
          sys.flags.isolated and sys.flags.no_site,'use local setup')
    os.chdir('/')
    os.umask(0o022)
    for sig in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM):signal.signal(sig,signal.SIG_IGN)
    if action=='install':
        add(files)
        print('Single-thread option installed, switched off. Both services verified.')
    elif action=='remove':
        remove()
        print('Single-thread option removed. Response services verified.')
    else:raise SystemExit(2)
