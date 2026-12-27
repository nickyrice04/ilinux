#!/usr/bin/python3
"""Load-aware J716c CPU requests. The iLinux thermal manager alone owns the hardware.

Build 79 port, stage A (summit/bridge79/cpu): exact 79 identity, the kernel CPU zone,
fast-die limit, sensor agreement and thermal pressure as extra gates, and no request
above 2964 MHz because 79 runs the vendor thermal manager without the receipt gate."""
import ctypes as ct
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import socket
import stat
import sys
import time

UID = 1000
BASE = 2100
# Stage A: the single-thread levels (3240 and up) need the thermal wrapper's receipt gate,
# which does not run on 79. They are not admitted at all.
ADMITTED = frozenset((1344, 1644, BASE, 2304, 2652, 2964))
# One byte chooses a fixed policy, never a clock, a pathname, a program, or a duration.
# Values are (ceiling on load, idle limit while pinned, pre-arm when not pinned).
MODES = {b'S': (BASE, BASE, False), b'A': (2652, BASE, False),
         b'E': (2304, BASE, False), b'D': (2652,1644,False),
         b'Q': (2304,1644,False), b'F': (2964,BASE,False),
         b'R': (2652,BASE,True), b'I': (2652,1344,False),
         b'L': (BASE,1644,False),
         b'H': (2964,BASE,False), b'J': (2964,BASE,False)}
REQ = Path('/run/ilinux-cpu/request')
STATE = REQ.parent/'thermal.json'
CPU = Path('/sys/devices/system/cpu')
POL = tuple(CPU/f'cpufreq/policy{i}' for i in (0,6,12))
AC = Path('/sys/class/power_supply/macsmc-ac/online')
PANEL = Path('/sys/class/backlight/apple-panel-bl/actual_brightness')
ROOT = Path('/var/lib/eyelinux-cpu')
MODE = ROOT/'mode'
HOLD = ROOT/'inhibit'
RUNTIME = Path('/run/eyelinux-cpu79')
OWN = RUNTIME/'owned'
STATUS = RUNTIME/'status'
TICKS = os.sysconf('SC_CLK_TCK')
CLOCK = lambda: time.clock_gettime(time.CLOCK_BOOTTIME)
IDENTITY = {
    '/usr/local/bin/ilinux-cpu':'4e30c8d5a4fa25f48cf8137835c9be6683df750ce80735efcdfa0dc40e0908fe',
    '/usr/local/lib/ilinux/thermald':'e838d27ca5bfce5dbda20e6e0cd12d9fdfd300f5848f05045a1aa5f107805413',
    '/etc/ilinux/thermal.json':'0580dc93d14dc9d41c6d57a3466e52fd76938fe09397889b4150ec0d5c8c4b6d',
}

def check(ok, msg):
    if not ok:
        raise RuntimeError(msg)

# Build 79 port (summit/bridge79/cpu, stage A). Exact identity of the one 79 build that was
# booted on this board, from /sys/kernel/notes and the loaded drivers' GNU build-ids.
K79 = {'release': '7.3.0-1-79-ARCH',
       'version': '#1 SMP PREEMPT_DYNAMIC Sat, 19 Dec 2026 17:10:09 +0000',
       'kernel': '2389aa22acac41230190e8051893809813dcfda4',
       'modules': {'apple_soc_cpufreq': 'e5bbc27d0dc4618065ea3ce41e5535c117598932',
                   'macsmc_hwmon': '5013d1091ab30442bc354018726699962b1cb235'}}
THERMAL = Path('/sys/class/thermal')
# 79's device tree CPU zone (t6050-cpu-thermal.dtsi @eaa4888ea110): one passive trip at 100 C,
# 20 C hysteresis, step_wise, bound to the three cluster cooling devices (max states = OPPs - 1).
CDEVS = {'cpufreq-cpu0': 15, 'cpufreq-cpu6': 15, 'cpufreq-cpu12': 20}

def gnu_id(blob):
    pos = 0
    while pos+12 <= len(blob):
        namesz, descsz, kind = (int.from_bytes(blob[pos+i:pos+i+4],'little') for i in (0,4,8))
        check(namesz<=64 and descsz<=4096, 'invalid note')
        pos += 12
        name = blob[pos:pos+namesz].rstrip(b'\0')
        pos += (namesz+3) & ~3
        desc = blob[pos:pos+descsz]
        pos += (descsz+3) & ~3
        if name==b'GNU' and kind==3:
            return desc.hex()
    return None

def identity79():
    u = os.uname()
    check(u.release==K79['release'] and u.version==K79['version'] and
          gnu_id(Path('/sys/kernel/notes').read_bytes())==K79['kernel'] and
          all(gnu_id(Path(f'/sys/module/{m}/notes/.note.gnu.build-id').read_bytes())==b
              for m,b in K79['modules'].items()), 'different kernel build')

def kernel_zone():
    """The CPU zone and its cooling devices, exactly as qualified offline."""
    zones = [z for z in THERMAL.glob('thermal_zone*') if (z/'type').read_text().strip()=='soc-die-thermal']
    check(len(zones)==1, 'kernel CPU zone missing')
    z, = zones
    check((z/'policy').read_text().strip()=='step_wise' and (z/'mode').read_text().strip()=='enabled' and
          (z/'trip_point_0_type').read_text().strip()=='passive' and
          int((z/'trip_point_0_temp').read_text())==100000 and
          int((z/'trip_point_0_hyst').read_text())==20000 and
          not (z/'trip_point_1_type').exists(), 'kernel CPU zone changed')
    # cdevN links only: sysfs also has cdevN_trip_point and cdevN_weight beside them.
    devs = [THERMAL/os.readlink(c).split('/')[-1] for c in z.glob('cdev*') if c.name[4:].isdigit()]
    check({(d/'type').read_text().strip(): int((d/'max_state').read_text()) for d in devs}==CDEVS and
          len(devs)==3, 'kernel CPU cooling changed')
    return z, tuple(devs)

def kernel_quiet(devs, hot):
    """False while the kernel throttles a cluster or the SMC reports thermal pressure."""
    if any(int((d/'cur_state').read_bytes())!=0 for d in devs):
        return False
    # mTPL: present on 79 (apple,thermal-pressure-key). Unknown scale, so only 0 admits a raise.
    return int((hot.parent/'thermal_pressure_level').read_bytes())==0

def kernel_limited(cap):
    """True while any cluster's effective ceiling is below what the manager applied for cap:
    a kernel frequency limit (PMP fast-die fallback or effort, CPU cooling, low-power profile)."""
    for p in POL:
        offered = {int(w) for w in (p/'scaling_available_frequencies').read_text().split()}
        offered.add(int((p/'cpuinfo_max_freq').read_text()))
        chosen = max([f for f in offered if f<=cap] or [min(offered)])
        if int((p/'scaling_max_freq').read_bytes())<chosen:
            return True
    return False

def zone_drift(zone, raw):
    """Fail closed when the kernel zone and the hwmon channel disagree on the same SMC key."""
    check(abs(int((zone/'temp').read_bytes())/1000-raw)<=2, 'die sensors disagree')


def platform():
    identity79()
    kernel_zone()
    check(          b'apple,j716c' in Path('/proc/device-tree/compatible').read_bytes().split(b'\0'),
          'different board or kernel')
    for f,digest in IDENTITY.items():
        p = Path(f)
        m = p.lstat()
        check(stat.S_ISREG(m.st_mode) and m.st_uid==0 and not m.st_mode & 0o022 and
              hashlib.sha256(p.read_bytes()).hexdigest()==digest, 'thermal installation changed')
    for p,top in zip(POL, (4380000,4380000,4608000)):
        check((p/'scaling_driver').read_text().strip()=='apple-cpufreq' and
              int((p/'cpuinfo_max_freq').read_text())==top, 'CPU policies changed')

def counters():
    with open('/proc/stat','rb') as f:
        vals = []
        for i in range(19):
            fields = f.readline().split()
            check(fields[0]==(b'cpu' if i==0 else b'cpu%d'%(i-1)), 'online CPU set changed')
            vals.append(sum(int(fields[k]) for k in (1,2,3,6,7)))
    return CLOCK(), vals

def utilization(old, cur):
    delta = cur[0]-old[0]
    check(.08<delta<.65,'sampling gap')
    cores = [(b-a)/(TICKS*delta) for a,b in zip(old[1],cur[1])]
    check(0<=cores[0]<=20 and min(cores[1:])>=0, 'invalid CPU sample')
    return cores[0],max(cores[1:])

class Demand:
    """Hysteresis for parallel work and a hot thread. No task inspection."""
    def __init__(self):
        self.confirm = self.light = self.quiet = self.free = 0
        self.busy = False
        self.idle = False
        self.arm = False
        self.stage = self.parallel = self.hold = 0

    def choose(self, mode, busy, top, pinned, temp):
        fast, idle, open_idle = MODES[mode]
        if mode==b'S' or temp>=76:
            self.__init__()
            return BASE
        # Reduce one stage before the hard cut. Require meaningful cooling to recover.
        if temp>=72:
            self.stage = 2
        elif self.stage==2 and temp<=64:
            self.stage = 1
        elif temp>=67 and self.stage<1:
            self.stage = 1
        elif temp<=61:
            self.stage = 0
        if mode in (b'H',b'J'):
            # Treat a short burst like light work. After three parallel samples use the
            # measured all-core limit, retaining it through up to a second of lighter work.
            self.parallel = min(3,self.parallel+1) if busy>=4 else 0
            self.hold = 10 if self.parallel==3 else max(0,self.hold-1)
            if self.hold:
                fast = 2652 if mode==b'H' else 2304
        # One strong sample for a large parallel burst, two for a single busy core.
        demand = busy>=2.5 or (busy>=1.8 and top>=.45) or top>=.80
        self.confirm = min(4,self.confirm+1) if demand else 0
        self.light = min(4,self.light+1) if busy<1.25 and top<.57 else 0
        if busy>=5.5 or self.confirm>=2:
            self.busy = True
        elif self.light>=2:
            self.busy = False
        quiet = pinned and busy<1.16 and top<.46
        self.quiet = min(30,self.quiet+1) if quiet else 0
        if self.quiet>=25:
            self.idle = True
        if not pinned or self.busy or top>.63 or busy>1.55:
            self.idle = False
        self.free = min(22,self.free+1) if not pinned else 0
        self.arm = open_idle and self.free>=20
        if (self.busy or self.arm) and fast>BASE:
            if self.stage==2:
                return min(2304,fast)
            if self.stage:
                return min(2652,fast)
            return fast
        return idle if self.idle else BASE

def safe_open(path, flags, owner):
    fd = os.open(path,flags | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        st = os.fstat(fd)
        check(stat.S_ISREG(st.st_mode) and st.st_uid==owner and st.st_nlink==1
              and not st.st_mode & 0o022, 'unsafe control file')
        return fd
    except BaseException:
        os.close(fd)
        raise

def mode():
    fd = safe_open(MODE,os.O_RDONLY,UID)
    try:
        raw = os.pread(fd,2,0)
        return raw if raw in MODES else b'S', os.fstat(fd).st_mtime_ns
    finally:
        os.close(fd)

def atomic(path, data):
    tmp = path.with_suffix('.tmp')
    with tmp.open('w') as out:
        out.write(data)
    os.replace(tmp,path)

def request(fd):
    st = os.fstat(fd)
    check(st.st_nlink==1 and os.path.samestat(st,REQ.stat(follow_symlinks=False)),
          'request file replaced')
    data = os.pread(fd,24,0)
    check(data.endswith(b'\n') and data[:-1].isdigit() and len(data)<=12,
          'invalid external request')
    return int(data),st.st_mtime_ns

def write(fd, expected, mhz):
    check(mhz in ADMITTED and expected[0] in {n*1000 for n in ADMITTED},
          'out-of-policy change')
    new = (str(mhz*1000)+'\n').encode('ascii')
    check(len(new)==8 and os.fstat(fd).st_size==8 and request(fd)==expected,
          'external request, yielding')
    # ilinux-cpu uses this same kHz input. One equal-sized write avoids a truncated read.
    check(os.pwrite(fd,new,0)==8,'short request write')
    got = request(fd)
    check(got[0]==mhz*1000,'request changed')
    return got

def restore():
    """Also runs independently from ExecStopPost when the main process was killed."""
    if not OWN.exists():
        return
    marker = json.loads(OWN.read_text())
    fd = safe_open(REQ,os.O_RDWR,0)
    try:
        cur = request(fd)
        # The pre-write marker also covers a kill in between the write and its receipt.
        if cur[0]!=BASE*1000 and (list(cur)==marker['from'] or cur[0]==marker['pending']):
            write(fd,cur,BASE)
        OWN.unlink(missing_ok=True)
    finally:
        os.close(fd)

def change(fd, previous, new):
    if new*1000 == previous[0]:
        return previous
    atomic(OWN,json.dumps({'from':previous,'pending':new*1000}))
    got = write(fd,previous,new)
    if new==BASE:
        OWN.unlink(missing_ok=True)
    else:
        atomic(OWN,json.dumps({'from':got,'pending':None}))
    return got

def balanced():
    """Bounded, read-only query. Missing power-profile service means no boost."""
    lib = ct.CDLL('/usr/lib/libsystemd.so.0')
    ptr, string = ct.c_void_p, ct.c_char_p
    bus = ptr()
    prop = string()
    name = b'org.freedesktop.UPower.PowerProfiles'
    path = b'/org/freedesktop/UPower/PowerProfiles'
    lib.sd_bus_open_system.argtypes = [ct.POINTER(ptr)]
    lib.sd_bus_set_method_call_timeout.argtypes = [ptr,ct.c_uint64]
    lib.sd_bus_get_property_string.argtypes = [ptr,string,string,string,string,ptr,ct.POINTER(string)]
    lib.sd_bus_flush_close_unref.argtypes = [ptr]
    lib.sd_bus_flush_close_unref.restype = ptr
    if lib.sd_bus_open_system(ct.byref(bus)) < 0:
        return False
    try:
        if lib.sd_bus_set_method_call_timeout(bus,250000)<0:
            return False
        ret = lib.sd_bus_get_property_string(bus,name,path,name,b'ActiveProfile',None,ct.byref(prop))
        return ret>=0 and prop.value==b'balanced'
    finally:
        if prop:
            ct.CDLL(None).free(prop)
        lib.sd_bus_flush_close_unref(bus)

def health(s, now):
    check(-.5<now-s['t']<2.6 and 1<s['die_c']<100, 'stale or invalid thermal state')
    check(s['fan_assist']['status']=='idle' and not s['fan_assist']['engaged'] and
          len(s['fans_rpm'])==2 and all(type(i) is int and 0<=i<10000 for i in s['fans_rpm']),
          'fan status')
    check(not any(s['events'].get(k) for k in ('down','hard','sensor-lost')),
          'thermal event')
    check(s['config']['safe_mhz']==BASE and s['config']['floor_mhz']==1344 and
          s['config']['fan_assist'] is True, 'thermal configuration')
    return s['die_c']

def sensors():
    h, = [p for p in Path('/sys/class/hwmon').glob('hwmon*')
          if (p/'name').read_text().strip()=='macsmc_hwmon']
    label, = [p for p in h.glob('temp*_label') if p.read_text().strip()=='TCMb']
    return h/(label.name.split('_')[0]+'_input')

def pinned():
    # True if any cluster has a high minimum. A higher ceiling can force power up.
    return any(int((p/'scaling_min_freq').read_text())>=1308000 for p in POL)

def notify(body):
    name = os.environ['NOTIFY_SOCKET']
    with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as s:
        s.settimeout(.3)
        s.sendto(body.encode('ascii'),('\0'+name[1:]) if name.startswith('@') else name)

# Included in the pinned requester, after the original safeguards.
LIGHT_SWITCH = Path('/var/lib/eyelinux-light/level')
LIGHT_WAKE = Path('/var/lib/eyelinux-response/active')
LIGHT_RECEIPT = RUNTIME/'light-ok'
LIGHT_LEVELS = {b'1':3240,b'2':3696,b'3':4044,b'4':4308,b'5':4608}

def light_control(path):
    fd=safe_open(path,os.O_RDONLY,UID)
    try:
        word=os.pread(fd,2,0)
        if path==LIGHT_SWITCH and len(word)==1 and word in b'abcde':
            # A benchmark writes a short lease. A killed lab cannot select a
            # new permanent level, including after a reboot or a long pause.
            stamp=os.fstat(fd).st_mtime
            if not 0<=time.time()-stamp<110 or time.time()-stamp> CLOCK():
                return b'0'
            return bytes([word[0]-48])
        return word
    finally:
        os.close(fd)

def light_budget(hot):
    label=hot.parent/'power1_label'
    check(label.read_text().strip()=='Total System Power','power label')
    watts=int((hot.parent/'power1_input').read_bytes())/1e6
    check(0<watts<190,'system power')
    return watts

class Light:
    """A second gate after the normal request. Never raise an all-core policy."""
    def __init__(self):
        self.start=None
        self.until=0
        self.span=7.
        self.maximum=4608
    def release(self,now,rest):
        if self.start is not None:
            self.until=max(self.until,now+rest)
        self.start=None
    def limit(self,now,policy,target,code,busy,top,temperature,hot):
        if code!=b'H' or target!=2964 or policy.hold or not policy.busy or now<self.until:
            self.release(now,1.)
            return target
        try:
            level=LIGHT_LEVELS.get(light_control(LIGHT_SWITCH))
            if not level or level>self.maximum or light_control(LIGHT_WAKE)!=b'1':
                self.release(now,1.)
                return target
            running=self.start is not None
            # Ignore an occasional single-thread migration, never a second busy CPU.
            eligible=(.70<=busy<1.85 and top>=(.48 if running else .78) and
                      (running or policy.confirm>=2) and
                      all(int((p/'scaling_min_freq').read_bytes())==300000 for p in POL))
            if not eligible:
                self.release(now,.6)
                return target
            if temperature>=(66 if running else 60) or light_budget(hot)>=(31 if running else 24):
                self.release(now,4.)
                return target
            if self.start is None:self.start=now
            if not 0<=now-self.start<self.span:
                self.release(now,4.)
                return target
            atomic(LIGHT_RECEIPT,json.dumps([level*1000,now,self.start]))
            return level
        except (OSError,ValueError,TypeError,RuntimeError,OverflowError):
            self.release(now,4.)
            return target

# The early step is an optional *lower* stage of the same adaptive policy.
# All gates for a higher light-thread request are unchanged.
CADENCE = Path('/var/lib/eyelinux-cadence/active')

def cadence():
    fd=safe_open(CADENCE,os.O_RDONLY,UID)
    try:
        key=os.pread(fd,2,0)
        if key in (b'a',b'b'):
            age=time.time()-os.fstat(fd).st_mtime
            if not 0<=age<100 or age>CLOCK():return b'0'
            return b'1' if key==b'a' else b'2'
        check(key in (b'0',b'1',b'2'),'invalid cadence option')
        return key
    finally:
        os.close(fd)

def early_step(token,hot,thermal):
    # Only after the usual AC, display, cooldown, telemetry and ownership
    # checks. The ordinary power-profile and direct hotspot checks still run.
    if thermal>=60 or light_control(LIGHT_WAKE)!=b'1':
        return BASE
    if not all(int((p/'scaling_min_freq').read_bytes())==300000 for p in POL):
        return BASE
    raw=int(hot.read_bytes())/1000
    check(1<raw<100,'hotspot invalid')
    if raw>=60 or light_budget(hot)>=24:return BASE
    # Only the first step can be requested after one active sample.
    return 2964 if token[0] in (2304000,2964000) else 2304

class Governor:
    def __init__(self,fd,inhibit,hot):
        self.fd, self.inhibit, self.hot = fd, inhibit, hot
        self.token = request(fd)
        self.policy = Demand()
        self.prev = None
        self.light = Light()
        self.zone, self.cdevs = kernel_zone()
        self.choice = None
        self.override = self.token[0]!=BASE*1000
        self.inhibited = False
        self.next_profile = self.next_check = self.until = self.last_time = 0
        self.profile_ok = False
        self.cooling = False
        self.last_change = CLOCK()

    def set(self, target, reason):
        if target<=2964:self.light.release(CLOCK(),.6)
        if self.token[0] != target*1000:
            self.token = change(self.fd,self.token,target)
            self.last_change = CLOCK()
        return reason

    def normal(self,reason):
        self.policy = Demand()
        self.prev = None
        return self.set(BASE,reason)

    def evaluate(self, now, code):
        if code==b'S':
            return self.normal('stock selected')
        if AC.read_bytes().strip()!=b'1':
            self.next_profile = 0
            return self.normal('battery')
        if int(PANEL.read_bytes())<=0:
            return self.normal('display off')
        if now<self.until:
            return self.normal('guard hold')
        if now>=self.next_check:
            check((CPU/'online').read_text().strip()=='0-17' and
                  all((p/'scaling_governor').read_text().strip()=='schedutil' for p in POL),
                  'CPU policy changed')
            self.zone, self.cdevs = kernel_zone()
            self.next_check = now+3
        old, self.prev = self.prev, counters()
        if old is None:
            return self.set(BASE,'observing')
        busy, top = utilization(old,self.prev)
        timing = cadence() if code==b'H' and (busy>=.70 or self.token[0]>BASE*1000) else b'0'
        self.light.span = 2.1 if timing==b'2' else 7.
        self.light.maximum = 3696 if timing!=b'0' else 4608
        early = timing!=b'0' and .89<=busy<1.85 and top>=.65
        if not early and self.token[0]==BASE*1000 and not self.policy.busy and not self.cooling and (
                code in (b'A',b'E',b'F',b'H',b'J') and busy<1.8 and top<.8):
            self.policy.confirm = self.policy.parallel = 0
            self.policy.hold = max(0,self.policy.hold-1)
            return 'ready'
        s = json.loads(STATE.read_bytes())
        temperature = health(s,time.time())
        if not kernel_quiet(self.cdevs,self.hot):
            # Like a 76 C reading: hold for 6 s and until the die is back at 61 C.
            self.cooling = True
            self.until = now+6
            return self.normal('kernel cooling or pressure')
        if now-self.last_change>2.6:
            check(s['requested_khz']==self.token[0],'thermal acknowledgement missing')
        if temperature>=76:
            self.cooling = True
            self.until = now+6
        if self.cooling and temperature>61:
            return self.normal('cooling')
        self.cooling = False
        target = self.policy.choose(code,busy,top,pinned(),temperature)
        if (target==BASE and early and not self.policy.stage and not self.policy.hold
                and not self.policy.busy and self.token[0]<=2964000):
            target=early_step(self.token,self.hot,temperature)
        if target>BASE:
            if now>=self.next_profile:
                self.profile_ok = balanced()
                self.next_profile = CLOCK()+2
            if not self.profile_ok:
                return self.normal('power saver or profile unavailable')
            raw = int(self.hot.read_bytes())/1000
            check(1<raw<100,'hotspot invalid')
            zone_drift(self.zone,raw)
            if kernel_limited(s['cap_khz']):
                self.until = now+4
                return self.normal('kernel limit')
            if max(temperature,raw)>=76:
                self.cooling = True
                self.until = now+6
                return self.normal('cooling')
            if self.token[0]<=BASE*1000 and max(temperature,raw)>=66:
                return self.normal('warm start')
            if raw>=72:
                target = min(target,2304)
            elif raw>=67:
                target = min(target,2652)
            if AC.read_bytes().strip()!=b'1':
                return self.normal('battery')
            # Stage A: no single-thread level above 2964 (see ADMITTED).
        return self.set(target, 'pinned idle' if target<BASE else
                        'work' if target>BASE and self.policy.busy else
                        'headroom' if target>BASE else 'ready')

    def tick(self):
        cur = request(self.fd)
        now = CLOCK()
        try:
            fcntl.flock(self.inhibit,fcntl.LOCK_EX|fcntl.LOCK_NB)
            locked = False
        except BlockingIOError:
            locked = True
        try:
            if cur!=self.token:
                # Respect direct ilinux-cpu commands, even if the numeric value is identical.
                self.token = cur
                self.override = not (locked or self.inhibited) or cur[0]!=BASE*1000
                OWN.unlink(missing_ok=True)
                self.policy, self.prev = Demand(), None
            if not locked and self.inhibited and cur[0]==BASE*1000:
                self.override = False
            self.inhibited = locked
            try:
                desired = mode()
                if desired!=self.choice:
                    if self.choice is not None and cur[0]==BASE*1000:
                        self.override = False
                    self.choice = desired
                    self.prev, self.policy = None, Demand()
                    self.next_profile = 0
                if self.override:
                    return 'external control'
                if locked:
                    return self.normal('inhibited')
                if self.last_time and now-self.last_time>1.65:
                    self.until = now+4
                self.last_time = now
                return self.evaluate(now,desired[0])
            except (ArithmeticError,ValueError,RuntimeError,KeyError,TypeError,IndexError,OSError):
                if self.override:
                    return 'external control'
                self.until = now+5
                return self.normal('telemetry unavailable')
        finally:
            if not locked:
                fcntl.flock(self.inhibit,fcntl.LOCK_UN)

def service():
    stop = False
    def end(*_):
        nonlocal stop
        stop = True
    signal.signal(signal.SIGTERM,end)
    signal.signal(signal.SIGINT,end)
    restore()
    platform()
    fd = safe_open(REQ,os.O_RDWR,0)
    inhibit = safe_open(HOLD,os.O_RDONLY,0)
    try:
        runner = Governor(fd,inhibit,sensors())
        next_watchdog = 0
        shown = None
        while not stop:
            start = CLOCK()
            reason = runner.tick()
            code = runner.choice[0].decode() if runner.choice else '?'
            status = (code,reason,runner.token[0])
            if shown!=status or start>=next_watchdog:
                body = 'WATCHDOG=1'
                if shown!=status:
                    atomic(STATUS,json.dumps(dict(profile=code,state=reason,request_khz=runner.token[0],
                                                  since=start))+'\n')
                    body += f'\nSTATUS=Profile {code}, {reason}, request {runner.token[0]//1000} MHz'
                if shown is None:
                    body+='\nREADY=1'
                notify(body)
                next_watchdog = start+1.1
                shown = status
            delay = .8 if reason in ('battery','display off','stock selected','external control') else .20
            if code in ('H','J') and delay==.2:
                delay = .10
            time.sleep(max(.01,start+delay-CLOCK()))
    finally:
        os.close(inhibit)
        os.close(fd)
        restore()

if __name__=='__main__':
    check(os.getuid()==os.geteuid()==0 and sys.flags.isolated and sys.flags.no_site,
          'system service only')
    if sys.argv[1:]==['--restore']:
        restore()
    elif sys.argv[1:]==['--service']:
        service()
    else:
        raise SystemExit(2)

