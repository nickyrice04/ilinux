"""Cross-check the six read-only reports without expanding device access."""
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

LANES = ('cpu', 'power', 'graphics', 'media', 'inference', 'io')
SCHEMAS = dict(cpu='eyelinux.bridge79.cpu.probe/1', power='bridge79.power.probe/1',
               io='eyelinux.bridge79.io.probe/1',
               graphics=1, media='bridge79-media-probe/1', inference='bridge79.inference.probe/1')
IO_CONTRACT = Path(__file__).resolve().parent/'io/evidence/contract.json'
BUILDS = {'58':'ba9748c3cb3342c723a8046ad1f0fdb7090ea4b0',
          '79':'2389aa22acac41230190e8051893809813dcfda4'}
TRIAL_FLAGS = ('watchdog.open_timeout=900', 'panic=10', 'module_blacklist=apple_sep',
               'systemd.mask=eyelinux-cpu.service')
SETTLE = 240
HARD_STOP = 450
RESERVE = 45
TOTAL = 32
LAST_START = HARD_STOP - RESERVE - TOTAL


class Stop(Exception):
    def __init__(self, reason, code=2):
        self.code = code
        super().__init__(reason)


def require(test, reason, code=2):
    if not test:
        raise Stop(reason, code)


def encoded(obj):
    return (json.dumps(obj, sort_keys=True, allow_nan=False, ensure_ascii=True,
                       separators=(',', ':')) + '\n').encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def unique(items):
    data = dict(items)
    require(len(items) == len(data), 'repeated field')
    return data


def finite(n):
    return type(n) in (int, float) and math.isfinite(n)


def decode(data):
    def bad(_):
        raise Stop('bad number')
    def real(raw):
        n = float(raw)
        require(math.isfinite(n), 'bad number')
        return n
    doc = json.loads(data.decode('utf-8'), object_pairs_hook=unique,
                     parse_constant=bad, parse_float=real)
    require(type(doc) is dict, 'expected object')
    return doc


def release(build):
    require(build in BUILDS, 'unrecognized kernel')
    return f'7.3.0-1-{build}-ARCH'


def window(build, start, end=None):
    release(build)
    require(finite(start) and start >= SETTLE, 'not settled')
    if end is not None:
        require(finite(end) and 0 <= end-start <= TOTAL, 'invalid sample interval')
    if build == '79':
        require(start <= LAST_START and (end is None or end <= HARD_STOP - RESERVE),
                'outside safe observation window')


def header(lane, doc, code):
    require(type(code) is int and code in (0,1,2)
            and type(doc['exit']) is int and doc['exit']==code, lane + ' exit mismatch')
    require(type(doc['schema']) is type(SCHEMAS[lane]) and doc['schema']==SCHEMAS[lane],
            lane + ' schema mismatch')
    require(doc['verdict'] == ('pass','regression','unavailable')[code],
            lane + ' verdict mismatch')
    require(code == 0, lane + (' regression' if code == 1 else ' unavailable'), code)


def indexed(doc, need, lane):
    items = doc['checks']
    require(type(items) is list and len(items) <= 128, lane+' check inventory')
    rows = unique([(row['id'], row) for row in items])
    require(set(need) <= set(rows), lane+' missing checks')
    return rows


def validate_cpu(doc, build):
    require(doc['board_j716c'] is True and doc['kernel']['version_match'] is True,
            'CPU identity', 1)
    checks = indexed(doc, ['kernel.identity','kernel.modules','cpufreq.layout','cpufreq.driver',
                      'cpufreq.tables','hwmon.die_sensor','hwmon.fans','thermal.manager_fresh',
                      'thermal.manager_alive','services.ilinux-thermald.service',
                      'services.ilinux-cpu-ceiling.service','services.thermal_program',
                      'services.requester','files.identity','cpufreq.min','cpufreq.ceiling',
                      'kernel_thermal.layer','hwmon.power_label','thermal.config',
                      'thermal.events','thermal.fan_assist','thermal.cap_le_request'], 'CPU')
    require(checks['kernel.identity']['value']['build_id'] == BUILDS[build],
            'kernel identity mismatch',1)
    counts = Counter(row['status'] for row in checks.values())
    require({k:v for k,v in doc['counts'].items() if v} == dict(counts), 'CPU counts')
    for key,row in checks.items():
        if (key=='hwmon.thermal_pressure' and build=='79' and row['status']=='untested'
                and type(row['value']) is int and row['value']==0):
            continue
        require(row['status'] == 'pass','CPU health needs review', 1 if row['status']=='fail' else 2)
    require(doc['cpufreq']['online']=='0-17'
            and set(doc['cpufreq']['policies'])=={'policy0','policy6','policy12'},
            'core topology changed', 1)
    trial = build=='79'
    if trial:
        need_pressure = checks.get('hwmon.thermal_pressure',{})
        require(need_pressure.get('status')=='untested' and
                {'kernel_thermal.cpu_throttle','services.eyelinux-cpu79.service'}<=set(checks),
                '79 unverified pressure or cooling controls')
        require(checks['services.thermal_program']['value']=='/usr/local/lib/ilinux/thermald',
                '79 thermal program mismatch',1)
    require(all(doc['cmdline_flags'][k] is trial for k in TRIAL_FLAGS), 'trial policy mismatch',1)
    req = checks['services.requester']
    require(req['expect']==('masked' if trial else 'active')
            and req['value'][:2]==(['masked','inactive'] if trial else ['loaded','active']),
            'unexpected CPU requester',1)


def validate_power(doc, build):
    trial = build=='79'
    require(doc['settled'] is True, 'power sampling too early')
    require(doc['kernel']['board_ok'] is True and doc['kernel']['trial'] is trial,
            'power identity mismatch',1)
    c = doc['context']
    require(c['watchdog']['handle_boot_enabled']=='Y' and
            c['watchdog']['open_timeout']==('900' if trial else '0'), 'watchdog policy',1)
    require(type(c['ac_online']) is int and c['ac_online']==1, 'AC required')
    require(finite(c['die_mC']) and 0 < c['die_mC'] < 80000, 'thermal hold')
    for item, expected in dict(backlight=1, sound_cards=2, typec_ports=4).items():
        require(doc['classes'][item]==expected, 'onboard device count',1)
    require(not doc['summary'].get('regression') and not doc['summary'].get('risk'),
            'power anomalies need review')


def validate_graphics(doc, build):
    require(doc['tool']=='bridge79/graphics/probe.py' and doc['build']==build,
            'graphics provenance')
    checks = indexed(doc, ['gpu.driver','kernel.module_file','kernel.loaded_module_parameters','kernel.config',
                            'userspace.files','userspace.packages','uapi.pairing','uapi.evidence',
                            'x86.hardware_tso','cpu.sme_visibility'], 'graphics')
    # No build 79 sysfs parameter inventory existed before the first measurement.
    # The inference probe independently matches the loaded module's GNU note.
    require((build=='79' or 'kernel.loaded_module_identity' in checks) and
            doc['failed']==[] and all(r['ok'] is True for r in checks.values()),
            'graphics inconsistencies', 1)
    state = doc['runtime']['status']
    require(state in (('reference','qualified') if build=='58' else ('untested','qualified')),
            'graphics runtime needs review')
    require(re.fullmatch('[0-9a-f]{16}',doc['userspace_fingerprint']), 'graphics stack fingerprint')


def validate_media(doc, build):
    require(doc['platform']['board_ok'] is True, 'media board',1)
    require(doc['pending']==[] and doc['regressions']==[] and doc['unavailable']==[],
            'media checks incomplete')
    snap = doc['snapshot']
    safe = snap['speaker_safety']
    require(safe['selfcheck']['kernel']==release(build) and safe['selfcheck']['result']=='pass'
            and safe['unlock_param']=='0' and safe['supervisor']==1 and safe['macaudio_loaded'] is True,
            'speaker protection',1)
    require(len(snap['audio']['cards'])==2 and snap['engines']['count']>=7, 'media topology',1)


def validate_inference(doc,build):
    checks = doc['checks']
    require(doc['authorized'] is False and doc['unavailable']==[] and doc['regressions']==[],
            'inference guard',1)
    require(re.fullmatch('[0-9a-f]{64}',doc['stack']), 'inference inventory')
    require(checks['boot']==('guarded_trial' if build=='79' else 'default') and
            checks['drivers']=='pass' and checks['gpu']=='g17c_aurora'
            and checks['telemetry']=='pass' and checks['handoff']=='metadata_only',
            'inference runtime mismatch',1)
    require(checks['mlx']['extensions']>0 and checks['gguf']['binaries']>0
            and set(doc['workloads'])=={'dsh','fast_chat','mlx_cli','reader'}
            and set(doc['workloads'].values())==({'blocked_by_release'} if build=='79' else {'static_match_only'}),
            'inference admission changed',1)
    require(doc['snapshot']['ac_online'] is True and doc['snapshot']['fresh_thermal'] is True,
            'inference power or temperature')


IO_VALUES = {'kernel.identity','kernel.io_modules','usb.xhci','fs.root','fs.efi',
             'storage.nvme_controller','wifi.driver','bluetooth.driver','sd.controller'}


def io_public(doc):
    """Do not retain journal excerpts, mount details, names of peripherals or network state."""
    out = {k:doc[k] for k in ('schema','verdict','exit','counts')}
    out['kernel'] = {k:doc['kernel'][k] for k in
                     ('build','release','board_j716c','io_modules_loaded','uptime_s')}
    out['checks'] = [{k:row[k] for k in (('id','status','value')
                      if row['id'] in IO_VALUES else ('id','status'))} for row in doc['checks']]
    out['usb'] = {k:doc['usb'][k] for k in ('typec_ports','xhci')}
    out['journal'] = {k:doc['journal'][k] for k in ('state','entries','counts','boot_banner')}
    return out


def validate_io(doc, build):
    with IO_CONTRACT.open('rb') as f:
        raw = f.read(32769)
    require(digest(raw)=='a07087933fcd40b1870449b85c4def9bc5838086b3a4e7cad15f709b576933fc',
            'I/O contract changed')
    contract = decode(raw)
    expected = contract['check_ids']
    checks = indexed(doc,expected,'I/O')
    require(list(checks)==expected and len(expected)==27, 'unexpected I/O check set')
    for key, row in checks.items():
        require(row['status']=='pass','I/O attention needed for '+key,
                1 if row['status']=='fail' else 2)
    require(doc['counts']=={'pass':27,'fail':0,'skip':0,'untested':0,'warn':0}
            and all(type(n) is int for n in doc['counts'].values()), 'I/O count mismatch')
    kernel = doc['kernel']
    require(kernel['board_j716c'] is True and checks['kernel.identity']['value']==BUILDS[build],
            'I/O kernel mismatch',1)
    modules = kernel['io_modules_loaded']
    required = set(contract['required_modules']) | {'xhci_plat_hcd'}
    if build=='79':
        required.add('xhci_hcd')
    require(isinstance(modules,list) and required<=set(modules)<=set(contract['pinned_modules'][build])
            and len(set(modules))==len(modules)==checks['kernel.io_modules']['value'],
            'I/O module set',1)
    xhci = contract['build_specific_expect'][build]['usb.xhci']
    require(checks['usb.xhci']['value']==xhci==doc['usb']['xhci'] and doc['usb']['typec_ports']==4,
            'USB host stack',1)
    for key, expected_value in {'fs.root':'rw', 'fs.efi':'vfat',
            'storage.nvme_controller':['nvme-apple','apple-nvme','live'],
            'wifi.driver':['apple_centauri_t6050'],'bluetooth.driver':['btcentauri_t6050'],
            'sd.controller':['sdhci-pci']}.items():
        require(checks[key]['value']==expected_value,'I/O binding '+key,1)
    journal = doc['journal']
    require(journal['state']=='clean' and journal['counts']=={} and journal['boot_banner'] is True
            and type(journal['entries']) is int and journal['entries']>0, 'I/O journal incomplete')


VALIDATORS = dict(cpu=validate_cpu,power=validate_power,graphics=validate_graphics,io=validate_io,
                  media=validate_media,inference=validate_inference)


def lane_check(lane, doc, build, start, end):
    header(lane,doc,doc['exit'])
    kernel = doc['platform'] if lane=='media' else doc['kernel']
    require(kernel['build']==(int(build) if lane=='inference' else build),lane+' wrong build',1)
    if lane!='inference':
        require(kernel['release']==release(build),lane+' release mismatch',1)
    if lane!='graphics':
        stamp = (doc if lane=='cpu' else kernel)['uptime_s']
        require(finite(stamp) and start-1.2 <= stamp <= end+1.2, lane+' stale sample')
    VALIDATORS[lane](doc, build)


def fixed_devices(doc):
    # Only return counts and booleans, even if an attached webcam supplied a name.
    require(doc['schema']=='device-readiness/1' and doc['verdict']=='ready' and
            doc['camera']['ready'] is True, 'camera unavailable',1)
    devices = dict(camera=True,typec_ports=len(doc['usb']['typec_ports']))
    for k in ('wifi','bluetooth','sound_cards'):
        devices[k]=len(doc['onboard'][k])
    require(devices == dict(camera=True,typec_ports=4,wifi=1,bluetooth=1,sound_cards=2),
            'onboard devices changed',1)
    return devices


def boot_check(text):
    rows = [line.strip() for line in text.splitlines() if line.strip()]
    require(len(rows)==25 and rows[-1].startswith('PLANNED:') and
            all(x.startswith('OK ') for x in rows[:-1]), 'trial boot checks', 1)
    for prefix in ('kernel release','one-shot trial of our Stage 2','boot measurements',
                   'command line','module folder = bundle','watchdog auto-return armed'):
        require(sum(row[2:].strip().startswith(prefix+' ') for row in rows[:-1]) == 1,
                'incomplete trial proof')
    return 24
