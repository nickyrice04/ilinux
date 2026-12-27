"""AC-only comparison of a fixed text job under admitted automatic limits.

The production client has its own stock-only guard. The parent additionally
checks the hardware sensor, service mode and graphics memory every sample.
"""
from pathlib import Path
import json,os,time
from verified import LAB,require

def environment(mode,dest):
    require(mode in ('gpu','cpu'),'unrecognized device')
    cache=LAB/('mlx-'+mode)
    cache.mkdir(mode=0o700,exist_ok=True)
    env=dict(PATH='/usr/bin:/bin',HOME=str(cache),XDG_CACHE_HOME=str(cache/'cache'),
             XDG_CONFIG_HOME=str(cache/'config'),TMPDIR=str(dest),LANG='C.UTF-8',
             HF_HUB_OFFLINE='1',HF_DATASETS_OFFLINE='1',TRANSFORMERS_OFFLINE='1',
             HF_HUB_DISABLE_TELEMETRY='1',TOKENIZERS_PARALLELISM='false',DO_NOT_TRACK='1',
             OPENBLAS_NUM_THREADS='4',OMP_NUM_THREADS='4',OMP_WAIT_POLICY='PASSIVE')
    if mode=='gpu':
        # v0.7.56 can dereference an unavailable primitive when a fused
        # multi-request embedding falls back to Gather. Keep ordinary
        # indexed reads. Other backend fusions remain enabled.
        env['MLX_OMARCHY_PROLOGUE_FOLD']='0'
        env['VK_DRIVER_FILES']='/usr/share/vulkan/icd.d/asahi_icd.aarch64.json'
        env['XDG_RUNTIME_DIR']=os.environ['XDG_RUNTIME_DIR']
    return env
def python(mode):
    return LAB/{'cpu':'qpy','gpu':'qvk'}[mode]/'bin/python'
def resources(mode,start=False):
    require(Path('/sys/class/power_supply/macsmc-ac/online').read_text().strip()=='1','AC required')
    state=json.loads(Path('/run/ilinux-cpu/thermal.json').read_text())
    require(-.5<time.time()-state['t']<2.8 and 0<state['die_c']<79 and
            state['fan_assist']['status'] in ('idle','engaged') and len(state['fans_rpm'])==2 and
            all(type(rpm) is int and rpm>=0 for rpm in state['fans_rpm']) and
            not any(state['events'].get(k) for k in ('sensor-lost','down','hard')),'thermal guard')
    caps=[int(Path(f'/sys/devices/system/cpu/cpufreq/policy{k}/scaling_max_freq').read_text())
          for k in (0,6,12)]
    status=json.loads(Path('/run/eyelinux-cpu/status').read_bytes())
    require(status['profile'] in ('A','F','H','J','S','E') and
            status['state'] in ('ready','observing','work','stock selected','cooling','guard hold','warm start'),
            'unexpected governor state')
    require(state['requested_khz'] in (2100000,2304000,2652000,2964000) and
            state['cap_khz'] in (1992000,2304000,2652000,2964000) and
            all(x in (1992000,2304000,2652000,2964000) for x in caps[:2]) and
            caps[2] in (1980000,2292000,2580000,2880000),'unexpected CPU limits')
    if start:require(state['die_c']<62 and caps==[1992000,1992000,1980000] and
                     status['profile']=='S','stock and cooldown required before model load')
    avail=next(s for s in Path('/proc/meminfo').read_text().splitlines() if s.startswith('MemAvailable:'))
    require(int(avail.split()[1]) > ((64 if start else 16)<<20),'insufficient memory headroom')
    if mode=='gpu':
        mem,=Path('/sys/class/drm').glob('render*/device/gpu_memory')
        counts={k:int(v) for k,v in (s.split() for s in mem.read_text().splitlines())}
        require(counts['held_limit']-counts['user_committed'] > ((46 if start else 4)<<30),
                'insufficient GPU headroom')
    return state['die_c']

def recover(mode):
    # Between independent questions, let a warm GPU settle. The parent's
    # continuous thermal and power checks also stay active during this wait.
    temp=resources(mode)
    if temp<70:return
    started=time.monotonic()
    while temp>=62:
        require(time.monotonic()-started<140,'cooldown timeout')
        time.sleep(.5)
        temp=resources(mode)

def pace(mode):
    """Shorten a long stall by resting earlier between requests. Retain full recovery when hot."""
    temp=resources(mode)
    if temp<73:return 0
    began=time.monotonic()
    while temp>=69:
        if temp>=77 or time.monotonic()-began>6:
            recover(mode)
            break
        time.sleep(.25)
        temp=resources(mode)
    return time.monotonic()-began
