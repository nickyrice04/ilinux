"""Check the default boot or a future one-shot trial. No PM actions or policy writes."""
from pathlib import Path
import json, os, re, subprocess, sys, tempfile, time
sys.path.insert(0,str(Path(__file__).resolve().parent))
import preflight as pf
import prepare as p
from prepare import need
sys.path.insert(0,str(p.HERE.parent/'parity/src'))
from status import media_devices

VK=p.HERE.parent/'gains/bin/pkg/vulkan-tools/usr/bin/vulkaninfo'
VK_PIN='734844a3687dca6fef9a8967090680e402aafb0094ed2bce0297db4bee1dd282'
TRIAL_PIN='6aef23490892a2571c7018b7ea5f1d7cf40def2c64c7289b539eef55cae56c55'
HOST_ICD='/usr/share/vulkan/icd.d/asahi_icd.aarch64.json'
def active(unit):
    return subprocess.run(['/usr/bin/systemctl','is-active','--quiet',unit+'.service'],
                          timeout=8,check=False).returncode==0

def get(path):
    return Path(path).read_text().strip()

def check_boot(release):
    manifest=json.loads(p.read(p.OUT/'manifest.json',pf.MANIFEST))
    report=json.loads(p.read(p.OUT/'report.json',manifest['report.json']))
    trial=release==p.NEW
    loader=TRIAL_PIN if trial else report['observed_stage2']
    p.read(pf.LOCAL/(pf.NEXT if trial else pf.STAGE),loader)
    expected=report['payload'][release]
    markers=Path('/proc/device-tree/chosen/aurora,trial')
    if trial:
        need(markers.read_bytes().rstrip(b'\0')==pf.NEXT.encode(),'Unexpected trial')
    else:
        need(not markers.exists(),'Unexpected trial on the reference build')
    actual={}
    for row in get('/sys/firmware/aurora/boot_security/measurements').splitlines():
        label,value=row.split()[2::2]
        need(label not in actual,'Duplicate measurement')
        actual[label]=value
    need(actual=={'esp-initramfs':expected['initramfs.cpio.gz'],'esp-dtb':expected[p.TREE],
                  'esp-kernel':expected['Image.gz'],'next-stage':loader},'Wrong loader or payload')
    for ver,prefix in [(p.OLD,'fallback/root/'),(p.NEW,'root/')]:
        if ver==p.NEW and not trial: continue
        sub=prefix+str(p.MODULES/ver)+'/'
        wanted={k[len(sub):]:v for k,v in manifest.items() if k.startswith(sub)}
        need(wanted and p.inventory(Path('/')/p.MODULES/ver)==wanted,'Module content changed on '+ver)
    need(p.run('/usr/bin/findmnt','-no','FSTYPE','--mountpoint','/').strip()=='btrfs' and
         p.run('/usr/bin/findmnt','-no','SOURCE','--mountpoint','/').strip().startswith('/dev/nvme'),
         'Unexpected root')
    need(Path('/proc/device-tree/compatible').read_bytes().startswith(b'apple,j716c\0apple,t6050\0') and
         os.sysconf('SC_PAGE_SIZE')==16384,'Unexpected machine or page size')
    print(release,'loader and three payload hashes, installed modules, SSD root and 16K pages passed')

def thermal(release):
    need(active('ilinux-cpu-ceiling') and active('ilinux-thermald'),'Stock thermal services unavailable')
    need(get('/sys/devices/system/cpu/online')=='0-17','CPU count')
    freq=Path('/sys/devices/system/cpu/cpufreq')
    for i,peak in ((0,4380000),(6,4380000),(12,4608000)):
        policy=freq/f'policy{i}'
        need(get(policy/'scaling_driver')=='apple-cpufreq' and
             int(get(policy/'cpuinfo_max_freq'))==peak,'CPU policy drift')
    status=json.loads(get('/run/ilinux-cpu/thermal.json'))
    need(-1<time.time()-status['t']<4 and 0<status['die_c']<90 and len(status['fans_rpm'])==2 and
         all(isinstance(x,int) and x>=0 for x in status['fans_rpm']),'Thermal or fan telemetry')
    adaptive=active('eyelinux-cpu')
    if release==p.NEW:
        need(not adaptive and status['requested_khz']<=2100000,'Unexpected automatic CPU settings on trial')
    else:
        need(adaptive,'Default adaptive service missing')
    print('18 cores, three policies, temperature and two fan readings passed. Adaptive CPU active:',adaptive)

def graphics():
    drm=Path('/sys/class/drm')
    displays=[f for f in drm.glob('card*-eDP-*') if get(f/'status')=='connected' and get(f/'enabled')=='enabled']
    need(any((drm/f.name.split('-')[0]/'device/driver').resolve().name=='apple-drm' for f in displays),
         'No accelerated internal panel')
    need(any((f/'device/driver').resolve().name=='aurora' and os.access('/dev/dri/'+f.name,os.R_OK|os.W_OK)
             for f in drm.glob('renderD*')),'No accessible GPU')
    p.read(VK,VK_PIN)
    with tempfile.TemporaryDirectory() as home:
        info=subprocess.run([VK,'--summary'],env={'HOME':home,'XDG_RUNTIME_DIR':home,'LANG':'C',
                            'PATH':'/usr/bin','VK_DRIVER_FILES':HOST_ICD,'MESA_SHADER_CACHE_DISABLE':'true'},
                            capture_output=True,text=True,check=True,timeout=20)
    need('Apple M5 Max' in info.stdout and 'INTEGRATED_GPU' in info.stdout,'System Vulkan device')
    print('Internal display and M5 Max render node passed. System Vulkan enumerated the integrated GPU.')

def platform():
    found=media_devices()
    need(all(found.values()),'Missing AVE or ProRes codec')
    need('[none]' in get('/sys/power/pm_test') and
         'AllowSuspend=no' in get('/etc/systemd/sleep.conf.d/omarchy-sleep-disabled.conf').splitlines(),
         'Check suspend policy')
    can=p.run('/usr/bin/busctl','call','org.freedesktop.login1','/org/freedesktop/login1',
              'org.freedesktop.login1.Manager','CanSuspend').strip()
    need(can=='s "no"','Unexpected login suspend permission')
    print('All three media nodes found. Automatic suspend still disabled.')
    print('Sleep controller bound:',Path('/sys/bus/platform/drivers/apple-sleep/280600000.sleep-controller').exists(),
          'Kernel choices:',get('/sys/power/mem_sleep'))

def main():
    need(os.getuid()==os.geteuid()!=0,'Use the desktop account')
    release=os.uname().release
    need(release in (p.OLD,p.NEW),'Unrecognized kernel')
    check_boot(release)
    thermal(release)
    graphics()
    platform()
    if sys.argv[1:]==['--media']:
        import media_smoke
        media_smoke.main()
    print('This check does not test suspend, external displays, or private Vulkan workloads.')
if __name__=='__main__':
    if sys.argv[1:] not in ([],['--media']):raise SystemExit('Use compare.py [--media]')
    main()
