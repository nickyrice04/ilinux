"""Build two trial-only services from the frozen, installed CPU and thermal sources."""
from pathlib import Path
import hashlib, json, os, re, stat, time
if __name__ != '__main__':
    import guard71 as g
else:
    g=sys.modules[__name__]  # root runner prepends the pinned guard71.py

CPU_SOURCE = Path('/usr/local/lib/eyelinux-cpu-cadence.py')
HOT_SOURCE = Path('/usr/local/lib/eyelinux-thermal-light.py')
VENDOR = Path('/usr/local/lib/ilinux/thermald')
UNITS = Path('/etc/systemd/system')
RUN = Path('/run/systemd/system')
DROP = RUN/(g.DM+'.d')/'99-eyelinux-trial71.conf'
UNIT = RUN/g.CANDIDATE
BIN = g.TRIAL_CPU
FLAG = BIN/'mode'
PINS = {
    CPU_SOURCE:'d55eb09cd1b627722d47ac4661cdbdd9ec0808d06fe723424066dc094ff0b2f3',
    HOT_SOURCE:'4d125f5dad58f0854607dac3d1f59acdfcdeafa468b01efc0625041530fbecae',
    VENDOR:'e838d27ca5bfce5dbda20e6e0cd12d9fdfd300f5848f05045a1aa5f107805413',
    Path('/usr/local/bin/ilinux-cpu'):'4e30c8d5a4fa25f48cf8137835c9be6683df750ce80735efcdfa0dc40e0908fe',
    Path('/etc/ilinux/thermal.json'):'0580dc93d14dc9d41c6d57a3466e52fd76938fe09397889b4150ec0d5c8c4b6d',
    UNITS/g.CEILING:'b784d5c82bbbe488190d3f3830c8021a97f0803104f18695746ad4c817b9cc6e',
    UNITS/g.REQUESTER:'7eab44ecdb814476c0a211a37f10f9790d76ba8df1fff7da57621f62f82c56ff',
    UNITS/g.DM:'6c0df3f7aa8a6be16b89a4d37e09c10136dcde368e67d5a80ed27b4c566c9741',
}
BASE_DROPS = {
    UNITS/(g.DM+'.d')/'70-eyelinux-response.conf':'165896ceeba6f4d76a4ef0e5f62ac6246ed3d56a25e7305ea6673644f0e0f541',
    UNITS/(g.DM+'.d')/'80-eyelinux-thermal.conf':'a302eeb9a96f1b876f9a830d877531800b2b0269d4b610a4c236a142e95e8cba',
    UNITS/(g.REQUESTER+'.d')/'70-eyelinux-load.conf':'6cc96da0f67c8a58a1f9c88ae1f490190408f3a89a9c09cf0f0b7f70d5b569bc',
    UNITS/(g.REQUESTER+'.d')/'80-eyelinux-light.conf':'0633c202a5e16d9c692a9d294257a084595a34e752c6993ab0c277f70a792492',
    UNITS/(g.REQUESTER+'.d')/'90-eyelinux-cadence.conf':'e6541880eb60545245180b5eaad4b214cb31e610cdf7825089ea7ceaf9b262bc',
}
ORIGINAL = PINS|BASE_DROPS

def once(text, before, after):
    g.need(text.count(before)==1,'CPU source shape changed')
    return text.replace(before,after)

def assemble():
    fixed={p:g.file_blob(p,pin) for p,pin in ORIGINAL.items()}
    matches=f'''def confirmed_trial71():
    try:
        if os.uname().release!={g.NEW!r}: return False
        if Path({str(g.CHOSEN/'aurora,trial')!r}).read_bytes().rstrip(b'\\0')!={g.TRIAL.encode()!r}: return False
        if Path('/proc/cmdline').read_text().split().count({g.MASK!r})!=1: return False
        measurements={{}}
        for line in Path({str(g.MEASURE)!r}).read_text().splitlines():
            fields=line.split()
            if len(fields)!=5 or fields[2] in measurements: return False
            measurements[fields[2]]=fields[4]
        return measurements=={g.IMAGES[g.NEW]!r}
    except (OSError,UnicodeError,ValueError):return False

'''
    cpu=fixed[CPU_SOURCE].decode()
    cpu=once(cpu,'def platform():',matches+'def platform():')
    cpu=once(cpu,"os.uname().release=='"+g.OLD+"'","confirmed_trial71()")
    # Trial preferences live on tmpfs. Keep the stock command on the installed service as a veto.
    cpu=once(cpu,"MODE = ROOT/'mode'",f"MASTER = ROOT/'mode'\nMODE = Path({str(FLAG)!r})")
    cpu=once(cpu,"return raw if raw in MODES else b'S', os.fstat(fd).st_mtime_ns",
        """stamp=os.fstat(fd)
        if raw in (b'h',b'j'):
            age=time.time()-stamp.st_mtime
            raw=raw.upper() if 0<=age<=32 and age<=CLOCK() else b'S'
        if raw not in (b'H',b'J') or MASTER.read_bytes()!=b'H':
            raw=b'S'
        return raw,stamp.st_mtime_ns""")
    cpu=once(cpu,'if not level or level>self.maximum or',
             'if not level or level>3696 or level>self.maximum or')
    cpu=once(cpu,'self.light.span = 2.1 if timing==b\'2\' else 7.', 'self.light.span = 2.1')
    cpu=once(cpu,'check(mhz in ADMITTED and','check(mhz<=3696 and mhz in ADMITTED and')
    cpu=once(cpu,'def set(self, target, reason):',"""def set(self, target, reason):
        if target>2964:
            check(target in (3240,3696) and self.light.start is not None and
                  0<=CLOCK()-self.light.start<2.1,'trial light request')""")
    hot=fixed[HOT_SOURCE].decode()
    hot=once(hot,'def ey_original():',matches+'def ey_original():')
    hot=once(hot,"os.uname().release!='"+g.OLD+"'","not confirmed_trial71()")
    hot=once(hot,'0<=now-started<7.1','value<=3696000 and 0<=now-started<2.2')
    compile(cpu,'cpu71','exec')
    compile(hot,'thermal71','exec')
    unit=fixed[UNITS/g.REQUESTER].decode().split('[Install]')[0]
    unit=once(unit,'[Unit]','[Unit]\nConditionKernelVersion='+g.NEW+'\nConditionKernelCommandLine='+g.MASK)
    unit=once(unit,'Type=notify','Type=notify\nUMask=0022') if 'UMask=' not in unit else unit
    unit=once(unit,'Restart=on-failure','Restart=no')
    unit=unit.replace('/usr/local/lib/eyelinux-cpu.py',str(BIN/'request.py'))
    g.need(unit.count(str(BIN/'request.py'))==2 and 'ExecStopPost=' in unit,'CPU unit')
    thermal=f'[Service]\nExecStart=\nExecStart=/usr/bin/python3 -I -S -B {BIN}/thermal.py\n'
    return {BIN/'request.py':cpu.encode(),BIN/'thermal.py':hot.encode(),
            UNIT:unit.encode(),DROP:thermal.encode()}

def root_path(p,dir_only=False):
    s=p.lstat()
    g.need(p.resolve()==p and s.st_uid==0 and not s.st_mode&0o022 and
           (stat.S_ISDIR(s.st_mode) if dir_only else stat.S_ISREG(s.st_mode) and s.st_nlink==1),
           'Unsafe root path '+str(p))

def layout(installed):
    for p in ORIGINAL:
        root_path(p)
    for p in (RUN,Path('/run'),UNITS,UNITS/(g.DM+'.d')):
        root_path(p,True)
    expected=[str(p) for p in BASE_DROPS if p.parent.name==g.DM+'.d']
    if installed:expected.append(str(DROP))
    g.need(g.sc('show','-P','DropInPaths',g.DM).split()==expected,'Unexpected thermal drop-ins')
    g.need(g.sc('show','-P','LoadState',g.REQUESTER)=='masked' and not g.running(g.REQUESTER),
           'Original CPU requester must be masked for this trial')
    if installed:
        root_path(BIN,True)
        g.need(set(BIN.iterdir())=={BIN/'request.py',BIN/'thermal.py',FLAG},'Trial directory changed')
        for path,value in assemble().items():
            root_path(path)
            g.need(path.read_bytes()==value,'Trial file changed')
        g.need(g.sc('show','-P','FragmentPath',g.CANDIDATE)==str(UNIT) and
               not g.sc('show','-P','DropInPaths',g.CANDIDATE),'Trial unit differs')
    else:
        g.need(not any(os.path.lexists(p) for p in (BIN,UNIT,DROP)) and
               g.sc('show','-P','LoadState',g.CANDIDATE)=='not-found','Existing trial')
    g.need(g.running(g.DM) and g.running(g.CEILING),'Stock services not running')

def create(path,content,mode,uid=0):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,mode)
    try:
        g.need(os.write(fd,content)==len(content),'Short trial file write')
        os.fchmod(fd,mode)
        os.fchown(fd,uid,0)
    finally:
        os.close(fd)

def verify_pid(unit,script):
    fields=g.properties(unit,'MainPID','ActiveState','NRestarts')
    pid=int(fields['MainPID'])
    g.need(fields['ActiveState']=='active' and pid>1 and fields['NRestarts']=='0','Unexpected process '+unit)
    args=Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
    g.need(os.fsencode(script) in args,'Unexpected service executable')

def rollback(paths,drop_dir,started,hot):
    # Do not take down the thermal manager. Its vendor ExecStopPost on restart
    # restores safe CPU limits and fan control independently.
    if started:g.sc('stop',g.CANDIDATE)
    for p in (UNIT,DROP):
        if p in paths:p.unlink(missing_ok=True)
    g.sc('daemon-reload')
    if DROP in paths:
        g.sc('restart',g.DM)
        time.sleep(1.4)
        verify_pid(g.DM,VENDOR)
    g.ready_stock(hot)
    for p in (FLAG,BIN/'thermal.py',BIN/'request.py'):
        if p in paths:p.unlink(missing_ok=True)
    if BIN in paths:BIN.rmdir()
    if drop_dir and DROP.parent.exists() and not any(DROP.parent.iterdir()):DROP.parent.rmdir()
    layout(False)

def switch(action):
    import fcntl,signal
    g.need(os.getuid()==os.geteuid()==0 and sys.flags.isolated and sys.flags.no_site,'isolated root required')
    g.identify()
    g.need(action in ('start','restore'),'Unknown operation')
    g.need(g.invoke('/usr/bin/findmnt','-no','FSTYPE','--mountpoint','/run')=='tmpfs','Expected tmpfs')
    hot=g.check_cpu()
    files=assemble()
    lock=os.open('/var/lib/eyelinux-cpu/inhibit',os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW)
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if action=='restore':
            layout(True)
            rollback(set(files)|{BIN,FLAG},False,True,hot)
            print('Trial controller removed. Stock limits and original thermal manager confirmed.')
            return
        g.supply()
        layout(False)
        verify_pid(g.DM,VENDOR)
        g.ready_stock(hot)
        g.need(all(Path('/var/lib/eyelinux-'+key).read_bytes()==value
                   for key,value in [('cpu/mode',b'H'),('cadence/active',b'2'),('light/level',b'2'),
                                     ('response/active',b'1')]),'Expected the measured adaptive profile')
        made=set()
        drop_dir=started=False
        blocked=signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGHUP,signal.SIGINT,signal.SIGTERM})
        try:
            BIN.mkdir(mode=0o755)
            made.add(BIN)
            BIN.chmod(0o755)
            if not DROP.parent.exists():
                DROP.parent.mkdir(mode=0o755)
                drop_dir=True
            root_path(DROP.parent,True)
            create(FLAG,b'S',0o600,1000)
            made.add(FLAG)
            for path,data in files.items():
                create(path,data,0o644)
                made.add(path)
            g.sc('daemon-reload')
            layout(True)
            g.supply()
            g.sc('restart',g.DM)
            time.sleep(1.5)
            verify_pid(g.DM,BIN/'thermal.py')
            g.ready_stock(hot)
            started=True
            g.sc('start',g.CANDIDATE)
            time.sleep(1.4)
            verify_pid(g.CANDIDATE,BIN/'request.py')
            g.need(json.loads((g.SESSION/'status').read_bytes())['profile']=='S','Not at stock')
            g.ready_stock(hot)
        except BaseException:
            rollback(made,drop_dir,started,hot)
            raise
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK,blocked)
    finally:os.close(lock)
    print('Trial controller ready in /run at stock limits. Existing build 58 files unchanged.')
