"""One finite CPU requester experiment. The independent thermal owner is never restarted.

Invoked via Python -I -S -B and a pipe. Every root path, artifact digest, write
target and service name is fixed. No system file is replaced. The transient
override in /run affects only the requesting service. A normally disabled
75-second selector controls the two extra bounded windows. The trial ends
on supervisor EOF, stop signal, guard fault, external change or deadline.
"""
import hashlib,os,signal,fcntl,json,select,stat,subprocess,sys,time,contextlib
from pathlib import Path

UNIT='eyelinux-cpu.service'
SAFE='ilinux-thermald.service'
ROOT=Path('/run/eyelinux-reserve')
DROP=Path('/run/systemd/system/eyelinux-cpu.service.d')
OVERRIDE=DROP/'96-eyelinux-reserve.conf'
SCRIPT=ROOT/'requester.py'
KEY=ROOT/'selection'
FACTORY=Path('/usr/local/lib/eyelinux-cpu-cadence.py')
LOCK=Path('/var/lib/eyelinux-cpu/inhibit')
REQ=Path('/run/ilinux-cpu/request')
TELEMETRY=REQ.parent/'thermal.json'
STATUS=Path('/run/eyelinux-cpu/status')
PROFILE=Path('/sys/class/platform-profile/platform-profile-0/profile')
PANEL=Path('/sys/class/backlight/apple-panel-bl/actual_brightness')
AC=Path('/sys/class/power_supply/macsmc-ac/online')
BAT=Path('/sys/class/power_supply/macsmc-battery')
PREFIX=Path('/etc/systemd/system')
CONFIG=b'[Service]\nExecStart=\nExecStart=/usr/bin/python3 -I -S -B /run/eyelinux-reserve/requester.py --service\n'
PIN='e7b320f2d026ff40860fef5b05fc5fec861f75d48eb9ec407bf8cbef413f38bd'
UNITS={
    UNIT:'7eab44ecdb814476c0a211a37f10f9790d76ba8df1fff7da57621f62f82c56ff',
    UNIT+'.d/70-eyelinux-load.conf':'6cc96da0f67c8a58a1f9c88ae1f490190408f3a89a9c09cf0f0b7f70d5b569bc',
    UNIT+'.d/80-eyelinux-light.conf':'0633c202a5e16d9c692a9d294257a084595a34e752c6993ab0c277f70a792492',
    UNIT+'.d/90-eyelinux-cadence.conf':'e6541880eb60545245180b5eaad4b214cb31e610cdf7825089ea7ceaf9b262bc',
    SAFE:'6c0df3f7aa8a6be16b89a4d37e09c10136dcde368e67d5a80ed27b4c566c9741',
    SAFE+'.d/70-eyelinux-response.conf':'165896ceeba6f4d76a4ef0e5f62ac6246ed3d56a25e7305ea6673644f0e0f541',
    SAFE+'.d/80-eyelinux-thermal.conf':'a302eeb9a96f1b876f9a830d877531800b2b0269d4b610a4c236a142e95e8cba',
}
TOOLS={FACTORY:'d55eb09cd1b627722d47ac4661cdbdd9ec0808d06fe723424066dc094ff0b2f3',
    Path('/usr/local/lib/eyelinux-thermal-light.py'):'4d125f5dad58f0854607dac3d1f59acdfcdeafa468b01efc0625041530fbecae'}
CONTROLS={'cpu/mode':b'H','light/level':b'2','response/active':b'1','cadence/active':b'2'}
PAYLOAD=None
CLOCK=lambda:time.clock_gettime(time.CLOCK_BOOTTIME)
def must(condition,label):
    if not condition:raise RuntimeError(label)
def digest(b):return hashlib.sha256(b).hexdigest()
def owner(file,uid=0):
    st=file.lstat()
    must(file.resolve()==file and stat.S_ISREG(st.st_mode) and st.st_nlink==1
         and st.st_uid==uid and not st.st_mode&0o022,'unexpected file '+str(file))
    return st
def parent(p):
    st=p.lstat()
    must(p.resolve()==p and stat.S_ISDIR(st.st_mode) and st.st_uid==0 and
         not st.st_mode&0o022,'unexpected parent '+str(p))
def system(*args):
    proc=subprocess.run(['/usr/bin/systemctl',*args],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
         timeout=24,cwd='/',check=True,env={'PATH':'/usr/bin','LANG':'C','SYSTEMD_PAGER':'cat'})
    return proc.stdout.decode()
def state(unit,trial=False,*,pid_check=True):
    text=system('show',unit,'--property=LoadState,ActiveState,SubState,NeedDaemonReload,DropInPaths,ExecStart,ExecStopPost,MainPID,NRestarts,FragmentPath')
    row=dict(v.split('=',1) for v in text.splitlines() if '=' in v)
    paths=[str(PREFIX/f) for f in UNITS if f.startswith(unit+'.d/')]
    if trial:paths.append(str(OVERRIDE))
    must(row['LoadState']=='loaded' and row['FragmentPath']==str(PREFIX/unit) and
         row['DropInPaths'].split()==paths and row['NeedDaemonReload']=='no','unit drift '+unit)
    if unit==UNIT:
        target=SCRIPT if trial else FACTORY
        must(f'argv[]=/usr/bin/python3 -I -S -B {target} --service ;' in row['ExecStart'] and
             f'argv[]=/usr/bin/python3 -I -S -B {FACTORY} --restore ;' in row['ExecStopPost'],'requester drift')
    else:
        target=Path('/usr/local/lib/eyelinux-thermal-light.py')
        must(f'argv[]=/usr/bin/python3 -I -S -B {target} ;' in row['ExecStart'],'thermal unit drift')
    if pid_check:
        pid=int(row['MainPID'])
        must(row['ActiveState']=='active' and row['SubState']=='running' and pid>1 and
             row['NRestarts']=='0','service health')
        cmd=Path('/proc',str(pid),'cmdline').read_bytes().split(b'\0')
        must(os.fsencode(target) in cmd,'wrong live command')
        return pid
def check_host():
    must(os.uname().release=='7.3.0-1-58-ARCH' and b'apple,j716c' in
         Path('/proc/device-tree/compatible').read_bytes().split(b'\0'),'board or kernel')
    for p in (ROOT.parent,DROP.parent,LOCK.parent,STATUS.parent,TELEMETRY.parent):parent(p)
    for file,sha in [(PREFIX/k,v) for k,v in UNITS.items()]+list(TOOLS.items()):
        owner(file)
        must(digest(file.read_bytes())==sha,'review drift '+str(file))
    owner(LOCK)
    must(not any(os.path.lexists(p) for p in (ROOT,DROP)),'temporary path busy')
    return state(SAFE),state(UNIT)
def controls():
    values=[]
    for stem,val in CONTROLS.items():
        p=Path('/var/lib/eyelinux-'+stem)
        st=owner(p,1000)
        must(st.st_size==1 and p.read_bytes()==val,'owner preference changed')
        values.append((st.st_ino,st.st_mtime_ns))
    return values
def health(limit):
    must(int(AC.read_bytes())==1 and int(PANEL.read_bytes())>0 and
         PROFILE.read_bytes().strip()==b'balanced' and int((BAT/'capacity').read_bytes())>=99 and
         0<int((BAT/'temp').read_bytes())<420,'power, panel or battery')
    r=json.loads(TELEMETRY.read_bytes())
    st=json.loads(STATUS.read_bytes())
    must(st['profile']=='H' and st['state'] not in ('external control','telemetry unavailable') and
         st['request_khz']<=3696000 and 1<r['die_c']<limit and -.5<time.time()-r['t']<2.7 and
         r['fan_assist']['status']=='idle' and len(r['fans_rpm'])==2 and
         not any(r['events'].get(k) for k in ('down','hard','sensor-lost')),'health')
def neutral():
    deadline=CLOCK()+7
    while CLOCK()<deadline:
        try:
            t=json.loads(TELEMETRY.read_bytes())
            v=json.loads(STATUS.read_bytes())
            if (v['state']=='inhibited' and v['request_khz']==int(REQ.read_bytes())==t['requested_khz']==2100000
                 and t['cap_khz']==1992000):
                return True
        except (OSError,ValueError,KeyError):pass
        time.sleep(.09)
    return False
def hold():
    owner(LOCK)
    f=LOCK.open('rb')
    end=CLOCK()+5
    while True:
        try:fcntl.flock(f,fcntl.LOCK_SH|fcntl.LOCK_NB);return f
        except BlockingIOError:
            if CLOCK()>=end:
                f.close()
                raise RuntimeError('requester busy')
            time.sleep(.025)
def create(p,b,mode,uid=0):
    f=p.open('xb')
    try:
        with f:
            f.write(b)
            f.flush()
            os.fchmod(f.fileno(),mode)
            # The requester runs as 0:0 with an empty capability bounding
            # set. Give its group read access, never write access.
            if uid:os.fchown(f.fileno(),uid,0)
            os.fsync(f.fileno())
    except BaseException:
        p.unlink(missing_ok=True)
        raise
def remove(p,key):
    if not os.path.lexists(p):return
    owner(p)
    must(digest(p.read_bytes())==key,'changed root artifact')
    p.unlink()
class Trial:
    def __init__(self):
        self.directory=self.drop=self.configured=False
        self.pid=None
    def start(self):
        must(PAYLOAD is not None and digest(PAYLOAD)==PIN,'requester payload')
        self.safe,self.old=check_host()
        self.orig=controls()
        health(55)
        with hold():
            must(neutral(),'unowned CPU')
            ROOT.mkdir(mode=0o755)
            self.directory=True
            create(SCRIPT,PAYLOAD,0o500)
            owner(SCRIPT)
            must(digest(SCRIPT.read_bytes())==PIN,'requester readback')
            create(KEY,b'0',0o640,1000)
            self.key_id=owner(KEY,1000).st_ino
            DROP.mkdir(mode=0o755)
            self.drop=True
            create(OVERRIDE,CONFIG,0o644)
            self.configured=True
            system('daemon-reload')
            state(UNIT,True,pid_check=False)
            must(state(SAFE)==self.safe and controls()==self.orig and neutral(),'initial change')
            health(55)
            system('restart',UNIT)
            self.pid=state(UNIT,True)
            must(self.pid!=self.old and state(SAFE)==self.safe and neutral(),'requester startup')
    def observe(self,fd):
        deadline=CLOCK()+1510
        print('ACTIVE',self.pid,self.safe,flush=True)
        while True:
            must(CLOCK()<deadline,'trial deadline')
            must(Path('/proc',str(self.safe)).exists() and Path('/proc',str(self.pid)).exists(),'service loss')
            must(controls()==self.orig,'profile changed')
            health(77)
            if select.select([fd],[],[],.28)[0]:
                must(os.read(fd,1)==b'R','owner session ended')
                return
    def finish(self):
        if not self.directory:return
        # This private directory was atomically created by the guard and
        # remains root-owned. An owner chmod or extra link to their selector
        # must not prevent removal of the root-side override.
        parent(ROOT)
        KEY.unlink(missing_ok=True)
        if self.configured:
            # Remove the effect even if the owner closed unexpectedly mid-work.
            # ExecStopPost still checks the same ownership receipt in both cases.
            with hold():
                neutral()
                remove(OVERRIDE,digest(CONFIG))
                system('daemon-reload')
                state(UNIT,pid_check=False)
                system('restart',UNIT)
                must(state(UNIT) and state(SAFE)==self.safe and neutral(),'normal requester recovery')
        if self.drop:
            remove(OVERRIDE,digest(CONFIG))
            DROP.rmdir()
        remove(SCRIPT,PIN)
        ROOT.rmdir()
        must(state(SAFE)==self.safe and state(UNIT)>1,'post-trial PID')
        print('RESTORED',flush=True)
def main():
    must(os.getuid()==os.geteuid()==0 and sys.flags.isolated and sys.flags.no_site
         and os.environ.get('SUDO_UID')=='1000','isolated local privilege required')
    os.umask(0o022)
    job=Trial()
    def stop(*_):raise KeyboardInterrupt
    mask={signal.SIGHUP,signal.SIGTERM,signal.SIGINT}
    for s in mask:signal.signal(s,stop)
    try:
        signal.pthread_sigmask(signal.SIG_BLOCK,mask)
        job.start()
        signal.pthread_sigmask(signal.SIG_UNBLOCK,mask)
        job.observe(0)
    finally:
        signal.pthread_sigmask(signal.SIG_BLOCK,mask)
        job.finish()
if __name__=='__main__':main()
