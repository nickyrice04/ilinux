"""Fixed identifiers shared by the J716c trial tools. No hardware or policy writes."""
from pathlib import Path
import hashlib, json, os, re, stat, subprocess, sys, time

OLD = '7.3.0-1-58-ARCH'
NEW = '7.3.0-1-71-ARCH'
MASK = 'systemd.mask=eyelinux-cpu.service'
TRIAL = 'aurora/stage2-eye71.bin'
SLOT = 'aurora/eye71'
DTB = 't6050-j716c-j716s.dtb'
MEASURE = Path('/sys/firmware/aurora/boot_security/measurements')
CHOSEN = Path('/sys/firmware/devicetree/base/chosen')
MODULES = Path('/usr/lib/modules')
PLAIN = '6aef23490892a2571c7018b7ea5f1d7cf40def2c64c7289b539eef55cae56c55'
MANIFEST = '5ad950899f8b748a8f72cc7722b118635f802a1211c7ef1dc7bf55eb4d36ddd0'
IMAGES = {
    OLD: {'next-stage':'0449c2c5e110719b6e8b64f2d3946435a694f6e60b1e294603806a812509ade7',
          'esp-kernel':'51a9c575cbad6821a1a6b0c9faed73ee4d4a3502892fa493ab8e8a4442b4d0a8',
          'esp-dtb':'e885adebf1f90e582e59ad07ec315e3e3cc618ad35d675d7fb607601ebd0f8c0',
          'esp-initramfs':'aa245ebb33c3f737471ab6f03fb765bf597a71c8c022f3e0e31490b875641cc9'},
    NEW: {'next-stage':'4af3f43680a79a374a9e459931ad7086ad5cd2c4cdb7da4bef6662dbc05f1c54',
          'esp-kernel':'33c0faa477d2ce5804569f0d936ea7173bd50c34dbd48415459ca4f501dda2d0',
          'esp-dtb':'632d6cdd20d38a027c0b69a3de68bdedcae1d03dc9917f32a23b9b3df9aa8084',
          'esp-initramfs':'edddb4ee71e2a39468ac91e1acb758abc2e8b43ef3a1ce5a311460f375ca0a9a'},
}
ABI = {'Image.gz':'esp-kernel', DTB:'esp-dtb', 'initramfs.cpio.gz':'esp-initramfs'}
CPU_SYS = Path('/sys/devices/system/cpu')
AC_INPUT = Path('/sys/class/power_supply/macsmc-ac/online')
BATTERY = Path('/sys/class/power_supply/macsmc-battery')
PANEL_BL = Path('/sys/class/backlight/apple-panel-bl')
M = (300,1344,1644,1992,2304,2652,2964,3240,3504,3696,3876,4044,4176,4284,4308,4380)
P = (300,1308,1620,1980,2292,2580,2880,3180,3432,3648,3828,3984,4104,4188,4236,4284,4308,4332,4428,4512,4608)
STOCK = (1992000,1992000,1980000)
CLUSTERS = tuple(CPU_SYS/'cpufreq'/f'policy{i}' for i in (0,6,12))
BASELINE = Path('/run/ilinux-cpu')
TRIAL_CPU = Path('/run/eyelinux-71')
SESSION = Path('/run/eyelinux-cpu')
DM = 'ilinux-thermald.service'
CEILING = 'ilinux-cpu-ceiling.service'
REQUESTER = 'eyelinux-cpu.service'
CANDIDATE = 'eyelinux-trial71.service'

def need(ok, why):
    if not ok:
        raise RuntimeError(why)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def check_blob(data, expected):
    need(sha(data)==expected, 'Unexpected payload digest')
    return data

def file_blob(path, expected):
    path=Path(path)
    need(path.resolve()==path and path.is_file(), 'Unexpected file type '+str(path))
    return check_blob(path.read_bytes(),expected)

def field(path):
    return Path(path).read_text().strip()

def invoke(*args,timeout=30):
    need(os.path.isabs(args[0]),'Absolute command required')
    return subprocess.check_output(args,text=True,stdin=subprocess.DEVNULL,timeout=timeout,
                cwd='/',env={'LANG':'C','PATH':'/usr/bin','SYSTEMD_PAGER':''}).strip()

def sc(*args):
    return invoke('/usr/bin/systemctl',*args)

def properties(unit,*keys):
    return dict(line.split('=',1) for line in sc('show','--property='+','.join(keys),unit).splitlines())

def running(unit):
    return properties(unit,'ActiveState').get('ActiveState')=='active'

def measurements():
    actual={}
    for row in MEASURE.read_text().splitlines():
        parts=row.split()
        need(len(parts)==5 and parts[2] not in actual,'Malformed loader measurements')
        actual[parts[2]]=parts[4]
    return actual

def identify(target=NEW):
    need(target in IMAGES and os.uname().release==target,'Requires '+target)
    need(os.sysconf('SC_PAGE_SIZE')==16384 and os.uname().machine=='aarch64','Page size or architecture')
    need((CHOSEN.parent/'compatible').read_bytes().split(b'\0')[:2]==[b'apple,j716c',b'apple,t6050'],
         'Wrong Mac')
    for key,value in [('m1n1-stage1-version',b'1.0.0b19'),('m1n1-stage2-version',b'1.0.0b20'),
                      ('os-fw-version',b'27.2')]:
        need((CHOSEN/('asahi,'+key)).read_bytes().rstrip(b'\0')==value,'Firmware changed')
    need(measurements()==IMAGES[target],'Loader, board, kernel or initramfs changed')
    marker=CHOSEN/'aurora,trial'
    args=field('/proc/cmdline').split()
    need('ilinux.cpu=full' not in args,'Unexpected CPU override')
    if target==NEW:
        need(marker.read_bytes().rstrip(b'\0')==TRIAL.encode() and args.count(MASK)==1,
             'Wrong trial or missing CPU isolation')
    else:
        need(not marker.exists() and MASK not in args,'Not the default boot')

def supply():
    need(field(AC_INPUT)=='1' and int(field(BATTERY/'capacity'))>=35,
         'Connect AC and charge to at least 35 percent')
    need(int(field(PANEL_BL/'actual_brightness'))>0,'Keep the panel on')
    need('[none]' in field('/sys/power/pm_test').split(),'A power-management test is already selected')

def idle_minima(deadline=5.0):
    # iLinux can briefly raise the floors even with an unchanged ceiling.
    # Require a clean interval without forcing a lower minimum.
    end=time.monotonic()+deadline
    first=None
    while time.monotonic()<end:
        if all(int(field(p/'scaling_min_freq'))==300000 for p in CLUSTERS):
            if first is None: first=time.monotonic()
            if time.monotonic()-first>=.16:return
        else:first=None
        time.sleep(.04)
    raise RuntimeError('Elevated CPU minimum did not settle')

def check_cpu():
    need(field(CPU_SYS/'online')=='0-17','18 CPUs must be online')
    for i,(pol,freqs) in enumerate(zip(CLUSTERS,(M,M,P),strict=True)):
        need(field(pol/'scaling_driver')=='apple-cpufreq' and field(pol/'scaling_governor')=='schedutil',
             'Unexpected scaling driver or governor')
        need(tuple(map(int,field(pol/'scaling_available_frequencies').split()))==tuple(k*1000 for k in freqs)
             and int(field(pol/'cpuinfo_max_freq'))==freqs[-1]*1000,'Frequency table changed')
        need(set(map(int,field(pol/'related_cpus').split()))==set(range(6*i,6*i+6)),'Cluster membership')
    need(field('/sys/devices/system/cpu/cpuidle/current_driver')=='apple_idle','Apple CPU idle unavailable')
    idle_minima()
    found=[p for p in Path('/sys/class/hwmon').glob('hwmon*') if field(p/'name')=='macsmc_hwmon']
    need(len(found)==1,'SMC monitor missing or duplicated')
    hw=found[0]
    labels=[p for p in hw.glob('temp*_label') if field(p)=='TCMb']
    need(len(labels)==1 and field(hw/'power1_label')=='Total System Power','Hotspot or system power label')
    return hw/(labels[0].name.split('_')[0]+'_input')

def caps():
    return tuple(int(field(p/'scaling_max_freq')) for p in CLUSTERS)

def observe(hot,limit=70):
    data=json.loads((BASELINE/'thermal.json').read_bytes())
    need(-0.5<time.time()-data['t']<2.6 and 1<data['die_c']<limit and 1000<int(field(hot))<limit*1000,
         'Stale telemetry or temperature outside trial bounds')
    need(Path(data['sensor']).resolve()==hot.resolve(),'Thermal manager sensor mismatch')
    need(len(data['fans_rpm'])==2 and all(type(rpm) is int and 0<=rpm<10000 for rpm in data['fans_rpm'])
         and data['fan_assist']['status']=='idle' and data['fan_assist']['engaged'] is False,
         'Unexpected fan telemetry')
    need(not any(data['events'].get(k) for k in ('down','hard','sensor-lost')),'Thermal event this session')
    need(data['config']['safe_mhz']==2100 and data['config']['floor_mhz']==1344 and
         data['config']['fan_assist'] is True,'Unexpected thermal limits')
    watts=int(field(hot.parent/'power1_input'))/1e6
    need(0<watts<120,'Power reading outside trial bounds')
    return data,watts

def at_stock(hot,limit=65):
    data,_=observe(hot,limit)
    return (int(field(BASELINE/'request'))==data['requested_khz']==2100000
            and data['cap_khz']==1992000 and caps()==STOCK and not (SESSION/'owned').exists())

def ready_stock(hot,seconds=10,limit=65):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        if at_stock(hot,limit):
            time.sleep(.35)
            if at_stock(hot,limit):
                return
        time.sleep(.16)
    raise RuntimeError('Stock CPU limits not confirmed')

def trial_image(plain):
    check_blob(plain,PLAIN)
    need(plain.endswith(b'compress=zstd\n') and MASK.encode() not in plain[-320:], 'Boot line changed')
    result=plain[:-1]+b' '+MASK.encode()+b'\n'
    return check_blob(result,IMAGES[NEW]['next-stage'])
