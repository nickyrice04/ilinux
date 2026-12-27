#!/usr/bin/python3 -IB
"""Bridge 79 graphics qualification runner. Interface: INTERFACE.md. S2-d14 contract: contract-s2-d14.json.

  qual.py plan smoke|full|s2-d14             steps, bounds and pass rules (no device, no writes)
  qual.py cpu [--record]                     fixtures: lavapipe and synthetic positives and negatives; no device,
                                             nice 19, one thread; writes evidence/cpu-<stamp>/
  qual.py gpu smoke|full|s2-d14 --until HH:MM[:SS] [--steps ID,...]
                                             only inside a granted GPU slot; writes evidence/runs/<build>-<subset>-<stamp>/
  qual.py compare RUN [REF]                  re-evaluate a recorded run (against REF, a run directory, if given)
  qual.py d14-guard                          the static S2-d14 guard (hash, owner, mode, environment); no device
  qual.py ref58                              the build 58 reference commands

Exit: 0 pass, 1 regression, 2 unavailable or refused, 5 safety stop, 6 not ready or incomplete.
"""
import datetime as dt
import hashlib
import json
import os
import pwd
import re
import stat
import struct
import subprocess as sp
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent                    # summit/bridge79/graphics
sys.path.insert(0, str(ROOT / 'tools'))
try:
    import b79evidence as evidence_gate
finally:
    sys.path.pop(0)
LAB = ROOT.parents[1] / 'graphics'                        # summit/graphics (read only; its harness is reused)
HOME = Path(pwd.getpwuid(os.getuid()).pw_dir)
EVID = ROOT / 'evidence/runs'
PROFILES = ROOT / 'lab/profiles'
REFS = ROOT / 'refs'
VKQUAL, DRMPARAMS = ROOT / 'bin/vkqual', ROOT / 'bin/drmparams'
GLMATRIX = LAB / 'bin/glmatrix'
GLMATRIX_SHA = 'b7ce5a8e363ad904b6a34161c58f12bf9eba330cc4a13c2a17f2ccad64c9c206'
SYS_SO = Path('/usr/lib/libvulkan_asahi.so')
SYS_ICD = Path('/usr/share/vulkan/icd.d/asahi_icd.aarch64.json')
D14_DIR = HOME / '.local/share/eyelinux/parity-vulkan-53d0ae50e04'
D14_SO = D14_DIR / 'libvulkan_asahi.so'
D14_SHA = 'fb086459bd6b2ecfcab964b8c416de3559f15dfb0fbba07a3b0bf7da56a204b7'
D14_SIZE = 25081104
LVP = HOME / 'Projects/eyelinux/parity/bin/recent/bin/sys/vulkan-lavapipe-aurora'
LVP_SO = LVP / 'usr/lib/libvulkan_lvp.so'
LVP_SHA = '06d4d6a922591577b772d1f35e860d33d1fe9d2b74a80c6fc37231ec0a78e430'
VVL = HOME / 'Projects/eyelinux/parity/bin/sys/vulkan-validation-layers'
TSO_PROBE, TSO_PRELOAD, MP = LAB / 'bin/tso-probe', LAB / 'bin/tso-preload.so', LAB / 'bin/x86/mp'
BOX64_DIR = HOME / '.local/share/eyelinux/box64-b1a1667'
BOX64 = BOX64_DIR / 'bin/box64'
X86_SHA = {TSO_PROBE: 'd85154b3d95c228bcd6e2e02d0ac567c63769c53dd8c274815267065ae750b6a',
           TSO_PRELOAD: '9a9c4fecb65a14e906f319e43a909cc23fc5d3b9efea9c88f9c56b481c766b52',
           MP: '03bbd7f466bbcc671ead3be9cb03034a6e947bd47d978729c6decd9b3c684567',
           BOX64: '728b11e49b036354fade0d16e24b22bb0dd1796bdfae1cb11702497304ca4196'}
START_C, STOP_C, FOREIGN_MS = 60.0, 75.0, 40.0
FEATURE_DELTA_79 = 0x30          # RENDER_ and COMPUTE_TIMESTAMP_COPIES, g17/mod.rs @eaa4888e vs @84734bd0
VK_SCENES = ('compute_chain', 'burst', 'cross_queue', 'timestamps', 'render_rects', 'partial_render', 'msaa',
             'copies', 'indirect')
SIZE_LEVEL = {'cpu': 0, 'smoke': 1, 'full': 2}
OVERRIDE_RX = re.compile(r'^(VK_|MESA_|AGX_|ASAHI_|HK_|AURORA_|EYELINUX_|LIBGL_|GALLIUM_|__EGL_|__GLX_|'
                         r'LD_PRELOAD$|LD_LIBRARY_PATH$)')
VVL_RX = re.compile(r'VUID-|SYNC-HAZARD|Validation (Error|Warning)')
KSTOP = re.compile(r'2302600000\.gpu|\bagx|aurora|asahi|\bdart|rtkit|\basc\b|firmware|\bgpu\b|\bdrm\b|\[drm|'
                   r'(?<!\bc)hang|hang(?!e[ds]?\b|ing\b)|\bhung\b|hung_task|panic|oops|\bbug\b|call trace|'
                   r'watchdog|lockup|(?<!\bde)fault|fault(?!s?\b)|iommu|timed out|tainted', re.I)
# Recurring, measured on this machine (58 boot of 2026-12-21: bursts of 6 at error level every 15 min, 13:11:39,
# 13:26:39, ...): the power-management coprocessor declining an optional buffer. Not the GPU; exact text only.
BENIGN = (re.compile(r'^apple_pmp [0-9a-f]+\.pmp: RTKit: refused auxiliary buffer request [0-9a-f]{16}$'),)
EXIT = {'pass': 0, 'regression': 1, 'refused': 2, 'unavailable': 2, 'safety-stop': 5, 'no-reference': 6,
        'not-ready': 6, 'skipped': 6, 'incomplete': 6}

# ---------------------------------------------------------------------------------------------- plan
STEPS = {
    'S0': dict(kind='probe', gpu=False, expected=1, timeout=20,
               what='probe.py snapshot: module, uAPI pairing, userspace and launcher pins', rule='exit 0'),
    'S1': dict(kind='drmparams', gpu=True, expected=2, timeout=15,
               what='drmparams: DRM_IOCTL_VERSION and ASAHI_GET_PARAMS group 0 (read only)',
               rule='79 = 58 plus feature bits 4 and 5; every other field and the driver version 1.0.0 unchanged'),
    'S2-sys': dict(kind='vkqual', driver='sys', size='smoke', gpu=True, expected=10, timeout=60,
                   what='vkqual smoke on the system driver (Mesa d1c183b2c39)',
                   rule='9 scenes exact against CPU references; hashes equal to the 58 receipt'),
    'S2-d14': dict(kind='vkqual', driver='d14', size='smoke', gpu=True, expected=10, timeout=60,
                   what='vkqual smoke on the pinned private Dec 14 driver (Mesa 53d0ae50e04), own guard',
                   rule='as S2-sys, against the 58 S2-d14 receipt with the same library hash'),
    'S2-sys-repeat': dict(kind='vkqual', driver='sys', size='smoke', gpu=True, expected=10, timeout=60, ref='S2-sys',
                          what='vkqual smoke again', rule='hashes equal to S2-sys of this run and of 58'),
    'S2-sys-full': dict(kind='vkqual', driver='sys', size='full', gpu=True, expected=30, timeout=120,
                        what='vkqual full size (6000-submit burst, 1024 px partial renders)',
                        rule='exact; hashes equal to the 58 S2-sys-full receipt'),
    'S2-sys-validation': dict(kind='vkqual', driver='sys', size='smoke', validation=True, gpu=True, expected=30,
                              timeout=120, ref='S2-sys',
                              what='vkqual smoke under Khronos validation with synchronization validation',
                              rule='exact, same hashes, layer mapped, zero validation messages'),
    'S3-zink': dict(kind='glmatrix', gl='zink', gpu=True, expected=20, timeout=90,
                    what='glmatrix 37 OpenGL scenes on Zink over the system Vulkan driver',
                    rule='37/37 pass with the 58 image hashes'),
    'S3-native': dict(kind='glmatrix', gl='native', gpu=True, expected=20, timeout=90,
                      what='glmatrix 37 OpenGL scenes on native AGX GL',
                      rule='the 30 scenes that pass on 58 pass with the same hashes; the 7 known failures stay known'),
    'S4-forward_plus': dict(kind='app', cfg='godot:sys:forward_plus', gpu=True, expected=10, timeout=150,
                            what='Godot 4.6.3 Forward+ (Vulkan), 1200 frames, headless Weston',
                            rule='pixel digest equal to 58'),
    'S4-compat-zink': dict(kind='app', cfg='godot:sys:compat-zink', gpu=True, expected=10, timeout=150,
                           what='Godot 4.6.3 Compatibility through Zink', rule='pixel digest equal to 58'),
    'S4-mobile': dict(kind='app', cfg='godot:sys:mobile', gpu=True, expected=10, timeout=150,
                      what='Godot 4.6.3 Mobile (Vulkan)', rule='pixel digest equal to 58'),
    'S4-compat': dict(kind='app', cfg='godot:sys:compat', gpu=True, expected=10, timeout=150,
                      what='Godot 4.6.3 Compatibility on native GL', rule='pixel digest equal to 58'),
    'S5-vulkan': dict(kind='app', cfg='blender:sys:vulkan', gpu=True, expected=10, timeout=150,
                      what='Blender 5.2.3 EEVEE background render, Vulkan backend',
                      rule='render digest and pixel digest equal to 58'),
    'S5-gl-zink': dict(kind='app', cfg='blender:sys:gl-zink', gpu=True, expected=10, timeout=150,
                       what='Blender 5.2.3 EEVEE background render, OpenGL through Zink',
                       rule='render digest and pixel digest equal to 58'),
    'S6-tso': dict(kind='tso', gpu=False, expected=12, timeout=60,
                   what='x86: tso-probe, Box64 message-passing litmus with the TSO preload and a STRONGMEM=0 control',
                   rule='TSO on; 0 forbidden reorderings with TSO; the control must show reorderings'),
    'S7': dict(kind='kernel', gpu=False, expected=1, timeout=30,
               what='kernel log over the whole plan', rule='no new GPU, DART, firmware, hang, panic or error line'),
}
PLANS = {
    'smoke': ['S0', 'S1', 'S2-sys', 'S3-zink', 'S3-native', 'S4-forward_plus', 'S4-compat-zink', 'S5-vulkan',
              'S5-gl-zink', 'S6-tso', 'S7'],
    'full': ['S0', 'S1', 'S2-sys', 'S2-sys-repeat', 'S2-sys-full', 'S2-sys-validation', 'S3-zink', 'S3-native',
             'S4-forward_plus', 'S4-compat-zink', 'S4-mobile', 'S4-compat', 'S5-vulkan', 'S5-gl-zink', 'S6-tso', 'S7'],
    's2-d14': ['S0', 'S2-sys', 'S2-d14', 'S7'],
}
NEEDS_REF = ('S1', 'S2-sys', 'S2-d14', 'S2-sys-repeat', 'S2-sys-full', 'S2-sys-validation')


def plan_bound(plan):
    """Seconds a plan needs before --until: expected durations, a readiness allowance per GPU step, and margin."""
    return sum(STEPS[s]['expected'] + (5 if STEPS[s]['gpu'] else 0) for s in plan) + 15


# ---------------------------------------------------------------------------------------------- helpers
def sha(p):
    with open(p, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def dump(path, obj):
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.' + path.name + '-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as out:
            out.write(json.dumps(obj, indent=1, sort_keys=True, default=str, allow_nan=False) + '\n')
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def tilde(s):
    s = str(s)
    return s.replace(str(HOME) + '/', '~/') if s.startswith(str(HOME) + '/') else s


def jlines(text):
    out = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('{'):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def load_json(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return None


def load_pins():
    return json.loads((ROOT / 'pins.json').read_text())


def build_of(pins, release=None):
    release = release or os.uname().release
    return next((b for b, k in pins['kernels'].items() if k['release'] == release), None)


def fingerprint(pins):
    return hashlib.sha256(json.dumps(pins['userspace']['files'], sort_keys=True).encode()).hexdigest()[:16]


def scrub(msg):
    """Kernel lines go into evidence: drop host and user names, serial numbers and MAC addresses."""
    msg = msg.replace(os.uname().nodename, '<host>').replace(HOME.name, '<user>')
    msg = re.sub(r'(?i)(serial\s*(number)?\s*[:=]\s*)\S+', r'\1<redacted>', msg)
    return re.sub(r'\b([0-9a-f]{2}:){5}[0-9a-f]{2}\b', '<mac>', msg, flags=re.I)


def pixel_digest(png_path):
    """SHA-256 (16 hex) of the decoded pixels and size; the same rule as tools/ref58.py."""
    lab_path()
    import png
    w, h, px = png.read(png_path)[:3]
    return hashlib.sha256(b'%dx%d:' % (w, h) + bytes(px)).hexdigest()[:16]


def renderer_ok(kind, r):
    if kind == 'soft':
        return 'llvmpipe' in r
    if kind == 'zink':
        return r.startswith('zink') and 'G17C' in r
    return 'G17C' in r and 'zink' not in r and 'llvmpipe' not in r


def drivers(pins):
    f = pins['userspace']['files']
    return {
        'sys': dict(id='sys', mesa='d1c183b2c39', so=SYS_SO, sha=f[str(SYS_SO)], icd=SYS_ICD, info='git-d1c183b2c3',
                    device='Apple M5 Max (G17C', binds=[]),
        # d14 and the lavapipe fallback share Mesa 53d0ae50e0: the device name and the mapped library tell them apart
        'd14': dict(id='d14', mesa='53d0ae50e04', so=D14_SO, sha=D14_SHA, icd=PROFILES / 'd14_icd.json',
                    info='git-53d0ae50e0', device='Apple M5 Max (G17C', binds=[D14_DIR]),
        'lvp': dict(id='lvp', mesa='53d0ae50e04 (lavapipe, CPU)', so=LVP_SO, sha=LVP_SHA, icd=PROFILES / 'lvp_icd.json',
                    info='git-53d0ae50e0', device='llvmpipe', binds=[LVP]),
    }


def icd_text(so):
    return json.dumps({'ICD': {'api_version': '1.4.370', 'library_arch': '64', 'library_path': str(so)},
                       'file_format_version': '1.0.1'}, indent=1, sort_keys=True) + '\n'


def file_identity(path, want_sha, *, mode=None, size=None, owner=False, need=None):
    """lstat identity: a regular file and no symlink, optionally owned by us with an exact mode and size; the
    content hash read through O_NOFOLLOW; `need` bytes must occur in it."""
    problems = []
    try:
        st_ = os.lstat(path)
    except OSError as e:
        return {'ok': False, 'problems': [f'missing ({e.strerror})'], 'sha256': None}
    if stat.S_ISLNK(st_.st_mode):
        problems.append('is a symlink')
    elif not stat.S_ISREG(st_.st_mode):
        problems.append('not a regular file')
    if owner and st_.st_uid != os.getuid():
        problems.append('owned by another user')
    if mode is not None and stat.S_IMODE(st_.st_mode) != mode:
        problems.append(f'mode {stat.S_IMODE(st_.st_mode):04o}, expected {mode:04o}')
    if size is not None and st_.st_size != size:
        problems.append(f'size {st_.st_size}, expected {size}')
    digest = None
    if not problems:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        with os.fdopen(fd, 'rb') as f:
            data = f.read()
        digest = hashlib.sha256(data).hexdigest()
        if digest != want_sha:
            problems.append('sha256 differs from the pin')
        if need and need not in data:
            problems.append(f'does not contain {need.decode()}')
    return {'ok': not problems, 'problems': problems, 'sha256': digest, 'inode': st_.st_ino,
            'mode': f'{stat.S_IMODE(st_.st_mode):04o}'}


# ---------------------------------------------------------------------------------------------- guards
def d14_guard(pins, *, so=D14_SO, dirp=D14_DIR, icd=PROFILES / 'd14_icd.json', env=None, write_icd=True,
              release=None):
    """Static guard of the S2-d14 case. No device is opened. A refusal affects S2-d14 only."""
    problems, notes = [], []
    rel = release or os.uname().release
    if rel not in {k['release'] for k in pins['kernels'].values()}:
        problems.append(f'kernel {rel} is not a pinned build (no override exists)')
    try:
        st_ = os.lstat(dirp)
        if stat.S_ISLNK(st_.st_mode) or not stat.S_ISDIR(st_.st_mode):
            problems.append('driver directory: a symlink or not a directory')
        else:
            if st_.st_uid != os.getuid():
                problems.append('driver directory: owned by another user')
            if st_.st_mode & 0o077:
                problems.append(f'driver directory: mode {stat.S_IMODE(st_.st_mode):04o} allows group or other access')
    except OSError:
        problems.append('driver directory: missing')
    ident = file_identity(so, D14_SHA, mode=0o400, size=D14_SIZE, owner=True, need=b'git-53d0ae50e0')
    problems += ['library: ' + p for p in ident['problems']]
    want = icd_text(D14_SO)
    if write_icd and not icd.exists():
        icd.parent.mkdir(parents=True, exist_ok=True)
        tmp = icd.with_name(icd.name + '.tmp')
        tmp.write_text(want)
        os.replace(tmp, icd)
    try:
        icd_ok = icd.read_text() == want
    except OSError:
        icd_ok = False
    if not icd_ok:
        problems.append('ICD manifest differs from the contract')
    own = load_json(dirp / 'asahi.json')
    if own != json.loads(want):
        notes.append("the release's own asahi.json differs in content from ours (ours is used)")
    for f in ('/usr/lib/libvulkan.so.1', '/usr/lib/libdrm.so.2'):
        try:
            if sha(f) != pins['userspace']['files'][f]:
                problems.append(f'host {f} differs from the pin')
        except OSError:
            problems.append(f'host {f} missing')
    bad = sorted(k for k in (os.environ if env is None else env) if OVERRIDE_RX.match(k))
    if bad:
        problems.append('override variables in the caller environment: ' + ', '.join(bad))
    return {'ok': not problems, 'problems': problems, 'notes': notes, 'release': rel, 'so_path': tilde(so),
            'so_sha256': ident.get('sha256'), 'so_mode': ident.get('mode'),
            'icd_path': tilde(icd), 'icd_sha256': hashlib.sha256(want.encode()).hexdigest() if icd_ok else None,
            'launcher': 'none (eyelinux-vulkan is never invoked)'}


def driver_guard(ctx, driver):
    drv = ctx.drv[driver]
    if driver == 'd14':
        return d14_guard(ctx.pins)
    ident = file_identity(drv['so'], drv['sha'])
    problems = ['library: ' + p for p in ident['problems']]
    if driver == 'sys':
        ok_icd = drv['icd'].is_file() and sha(drv['icd']) == ctx.pins['userspace']['files'][str(SYS_ICD)]
        icd_sha = sha(drv['icd']) if drv['icd'].is_file() else None
    else:
        d = load_json(drv['icd']) or {}
        ok_icd = d.get('ICD', {}).get('library_path') == str(drv['so'])
        icd_sha = sha(drv['icd']) if drv['icd'].is_file() else None
    if not ok_icd:
        problems.append('ICD manifest differs from the pin')
    return {'ok': not problems, 'problems': problems, 'so_path': tilde(drv['so']), 'so_sha256': ident.get('sha256'),
            'icd_path': tilde(drv['icd']), 'icd_sha256': icd_sha}


# ---------------------------------------------------------------------------------------------- kernel log
def kernel_snapshot():
    def j(extra):
        r = sp.run(['/usr/bin/journalctl', '-b', '-k', '--no-pager', '-o', 'cat', *extra], stdout=sp.PIPE,
                   stderr=sp.DEVNULL, text=True, timeout=30)
        return r.stdout.splitlines()
    return j([]), j(['-p', '3'])


def benign(msg):
    return any(b.match(msg.strip()) for b in BENIGN)


def kernel_line_stops(msg, priority=6):
    return not benign(msg) and (priority <= 3 or bool(KSTOP.search(msg)))


def kernel_stop_lines():
    """Replaces gfx.kernel_gpu_lines: every kernel line that would stop a plan (GPU, DART, firmware, hang, panic,
    or error level)."""
    every, err = kernel_snapshot()
    return [l for l in every if KSTOP.search(l) and not benign(l)] + ['ERR ' + l for l in err if not benign(l)]


def new_lines(a, b):
    return b[len(a):] if b[:len(a)] == a else [l for l in b if l not in set(a)]


class KernelWatch(threading.Thread):
    """Follows the kernel journal during a plan and records the first line that must stop it."""
    def __init__(self):
        super().__init__(daemon=True)
        self.lines, self.hit, self.proc = [], None, None

    def begin(self):
        self.proc = sp.Popen(['/usr/bin/journalctl', '-k', '-f', '-n', '0', '-o', 'json',
                              '--output-fields=MESSAGE,PRIORITY'], stdout=sp.PIPE, stderr=sp.DEVNULL, text=True)
        self.start()
        time.sleep(0.5)
        return self

    def run(self):
        for line in self.proc.stdout:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            msg = d.get('MESSAGE') or ''
            if isinstance(msg, list):
                msg = bytes(msg).decode('utf-8', 'replace')
            pri = int(d.get('PRIORITY', 6))
            stop = kernel_line_stops(msg, pri)
            self.lines.append({'t': round(time.time(), 2), 'priority': pri, 'stop': stop, 'message': scrub(msg)[:300]})
            if stop and self.hit is None:
                self.hit = scrub(msg)[:300]

    def close(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(3)
            except sp.TimeoutExpired:
                self.proc.kill()


# ---------------------------------------------------------------------------------------------- lab harness
_LAB = {}


def lab_path():
    p = str(LAB / 'src/lab')
    if p not in sys.path:
        sys.path.insert(0, p)


def lab():
    """summit/graphics/src/lab/gfx.py, imported read-only (-B) and redirected: runs and generated manifests go to
    this directory, the guard sampler stops at 75 C, on battery, at the slot end or on a kernel line, and the
    kernel-line count covers every stop line, not only GPU ones."""
    if 'gfx' in _LAB:
        return _LAB['gfx']
    sys.dont_write_bytecode = True
    lab_path()
    import gfx
    gfx.RUNS = EVID
    gfx.GEN = PROFILES / 'gen'
    gfx.QUIET = ROOT / 'lab/quiet.json'
    gfx.kernel_gpu_lines = kernel_stop_lines

    class Guard(gfx.Sampler):
        soft, deadline, kernel = False, None, None

        def __init__(self, root_pid_fn, hz=10, limit_C=STOP_C):
            super().__init__(root_pid_fn, hz=hz, limit_C=min(limit_C, STOP_C))

        def run(self):
            while not self.stop.is_set():
                r = gfx.sense()
                pid = self.root_pid_fn()
                if pid:
                    cl = gfx.drm_clients(gfx.descendants(pid))
                    r['tree_gpu_ns'] = {gfx.comm(p): sum(v.values()) for p, v in cl.items()}
                self.rows.append(r)
                if self.over is None:
                    if not Guard.soft and r['C'] > self.limit_C:
                        self.over = f'thermal:{r["C"]:.1f}'
                    elif not Guard.soft and not r['ac']:
                        self.over = 'battery'
                    elif Guard.kernel is not None and Guard.kernel.hit:
                        self.over = 'kernel'
                    elif Guard.deadline and time.time() > Guard.deadline:
                        self.over = 'slot-end'
                self.stop.wait(1 / self.hz)

    gfx.Sampler = Guard
    _LAB['gfx'], _LAB['Guard'] = gfx, Guard
    import png
    limits().install(sys.modules[__name__], gfx, png)   # tmpfs sizes, write limit, scope guard, GPU/lease gates
    return gfx


def limits():
    """tools/b79limits.py: cgroup v2 containment of `gpu` and the resource limits of the helper paths."""
    if 'limits' not in _LAB:
        p = str(ROOT / 'tools')
        if p not in sys.path:
            sys.path.insert(0, p)
        import b79limits
        _LAB['limits'] = b79limits
    return _LAB['limits']


def output_problems(**infos):
    """Evidence text over the read limit is a problem of its own, never a silent pass."""
    lim = limits().LIMITS
    return [f'{k} is {v["bytes"]} bytes; only the first {lim["text_head"]} and last {lim["text_tail"]} were read'
            for k, v in infos.items() if v['truncated']]


def lab_apps():
    lab()
    if 'apps' not in _LAB:
        import apps
        _LAB['apps'] = apps
    return _LAB['apps']


class Ctx:
    def __init__(self, out, build, pins, soft=False, deadline=None):
        self.out, self.build, self.pins, self.soft, self.deadline = Path(out), build, pins, soft, deadline
        self.fp = fingerprint(pins)
        self.drv = drivers(pins)
        self.steps = {}
        self.exclude = self.out
        self.started = dt.datetime.now().isoformat(timespec='seconds')

    def remaining(self):
        return self.deadline - time.time() if self.deadline else 1e9


def trial(ctx, out, argv, env, *, binds, timeout, uses=(), expect=None, client_match=None, display=None, gpu=True):
    gfx = lab()
    t = min(timeout, max(1.0, ctx.remaining() - 3))
    return gfx.trial(out, argv, env, home=Path(out) / 'home', binds=binds, display=display, timeout=t, uses=uses,
                     expect=expect, client_match=client_match, soft=ctx.soft or not gpu)


def summ(res):
    keys = ('status', 'rc', 'wall_s', 'kernel_new_lines', 'mesa', 'C_start', 'C_max', 'W_mean', 'J', 'client',
            'mapping', 'lock_wait_s')
    return {k: res.get(k) for k in keys if k in res}


def safety_kind(res):
    s = str(res.get('status'))
    if res.get('kernel_new_lines'):
        return 'kernel'
    if s == 'timeout':
        return 'timeout'
    if s.startswith('guard:'):
        g = s[6:]
        return 'kernel' if g == 'kernel' else 'thermal' if g.startswith('thermal') else g
    return None


def mapping_problems(res, uses):
    if not uses or 'mapping' not in res:
        return []
    m = res['mapping']
    if not isinstance(m, dict):
        return [f'client libraries not observed ({m})']
    out = []
    for k in uses:
        v = m.get(k) or {}
        if not v.get('mapped'):
            out.append(f'{k}: {tilde(v.get("want", "?"))} not mapped by the client')
        if v.get('other'):
            out.append(f'{k}: other drivers mapped: {[tilde(x) for x in v["other"]]}')
    return out


# ---------------------------------------------------------------------------------------------- evaluators (pure)
def eval_vkqual(text, res, drv, size, ref=None, validation=False, stderr='', uses=('vulkan',)):
    problems, warnings = [], []
    lines = jlines(text)
    dev = next((l for l in lines if 'device' in l), None)
    scenes = {}
    for l in lines:
        if 'scene' in l:
            if l['scene'] in scenes:
                problems.append(f'{l["scene"]}: reported twice')
            scenes[l['scene']] = l
    if dev is None:
        problems.append('no device line (no output, or setup failed)')
    else:
        if drv.get('device') and drv['device'] not in dev.get('device', ''):
            problems.append(f'device {dev.get("device")!r} is not {drv["device"]}')
        if drv['info'] not in (dev.get('driver_info') or ''):
            problems.append(f'driver_info {dev.get("driver_info")!r} is not driver {drv["id"]} ({drv["info"]})')
        if dev.get('inject'):
            problems.append(f'fault injection {dev["inject"]} active')
        if dev.get('size') != SIZE_LEVEL[size]:
            problems.append(f'size level {dev.get("size")}, expected {SIZE_LEVEL[size]}')
    for s in VK_SCENES:
        l = scenes.get(s)
        if l is None:
            problems.append(f'{s}: missing')
        elif l.get('status') != 'pass':
            problems.append(f'{s}: {l.get("status")} ({l.get("first_bad") or "no detail"})'[:300])
    warnings += [f'{s}: unknown scene' for s in scenes if s not in VK_SCENES]
    if res is not None:
        if res.get('status') != 'ok':
            problems.append(f'trial {res.get("status")}')
        if res.get('rc') != 0:
            problems.append(f'exit code {res.get("rc")}')
        problems += mapping_problems(res, uses)
        for k in ('gpu-fault', 'validation', 'mesa-error'):
            if (res.get('mesa') or {}).get(k):
                problems.append(f'{k}: {res["mesa"][k]} lines')
        if res.get('kernel_new_lines'):
            problems.append(f'{res["kernel_new_lines"]} new kernel stop lines')
    if validation:
        n = len(VVL_RX.findall(stderr))
        if n:
            problems.append(f'validation layer: {n} messages')
    hashes = {s: l.get('hash') for s, l in scenes.items()}
    statuses = {s: l.get('status') for s, l in scenes.items()}
    reference = None
    if ref is not None:
        mism = [f'{s}: hash {hashes.get(s)} != reference {h}' for s, h in sorted((ref.get('hashes') or {}).items())
                if h and hashes.get(s) != h]
        mism += [f'{s}: status {statuses.get(s)} != reference {st_}' for s, st_ in sorted((ref.get('statuses') or {}).items())
                 if statuses.get(s) != st_ and st_ == 'pass']
        reference = {'run': ref.get('run'), 'build': ref.get('build'), 'match': not mism, 'mismatches': mism}
        problems += mism
    return {'status': 'regression' if problems else 'pass', 'problems': problems, 'warnings': warnings,
            'device': dev, 'hashes': hashes, 'statuses': statuses, 'reference': reference,
            'scenes': {s: {'status': l.get('status'), 'hash': l.get('hash'), 'first_bad': l.get('first_bad'),
                           'ms': l.get('ms')} for s, l in scenes.items()}}


def eval_drmparams(cur, ref=None, cur_build=None, ref_build=None):
    problems, warnings = [], []
    if not cur or 'error' in cur:
        return {'status': 'unavailable', 'problems': [f'drmparams: {(cur or {}).get("error", "no output")} '
                                                      f'({(cur or {}).get("strerror", "")})'], 'warnings': []}
    if cur.get('driver') != 'aurora':
        problems.append(f'driver {cur.get("driver")}, expected aurora')
    if cur.get('version') != [1, 0, 0]:
        problems.append(f'driver version {cur.get("version")}, expected 1.0.0 (driver.rs at both pins)')
    if cur.get('gpu_generation') != 17 or cur.get('gpu_variant') not in ('C', 'S') or cur.get('chip_id') != '0x6050':
        problems.append('not the G17 GPU of the t6050 (M5 Max)')
    f = int(cur['features'], 16)
    if cur_build == '79' and f & FEATURE_DELTA_79 != FEATURE_DELTA_79:
        problems.append('79 must advertise feature bits 4 and 5 (G17 timestamp copies, g17/mod.rs @eaa4888e)')
    if cur_build == '58' and f & FEATURE_DELTA_79:
        warnings.append('58 advertises bits 4/5: the reading of g17/mod.rs @84734bd0 does not hold for this module')
    reference = None
    if ref:
        rf = int(ref['features'], 16)
        want = rf | FEATURE_DELTA_79 if (ref_build, cur_build) == ('58', '79') else \
            rf & ~FEATURE_DELTA_79 if (ref_build, cur_build) == ('79', '58') else rf
        mism = []
        if f != want:
            mism.append(f'features {f:#x}, expected {want:#x} (unexpected bits {f ^ want:#x})')
        for k in sorted(set(cur) | set(ref)):
            if k not in ('tool', 'features', 'feature_bits', 'date') and cur.get(k) != ref.get(k):
                mism.append(f'{k}: {cur.get(k)} != reference {ref.get(k)}')
        if cur.get('date') != ref.get('date'):
            warnings.append(f'driver date {cur.get("date")} != {ref.get("date")}')
        problems += mism
        reference = {'build': ref_build, 'match': not mism, 'mismatches': mism}
    return {'status': 'regression' if problems else 'pass', 'problems': problems, 'warnings': warnings,
            'params': cur, 'reference': reference}


def eval_glmatrix(text, res, kind, ref=None, uses=()):
    problems, warnings, known = [], [], []
    lines = jlines(text)
    head = next((l for l in lines if 'glmatrix' in l), None)
    scenes = {l['scene']: l for l in lines if 'scene' in l}
    if head is None:
        problems.append('no context line')
    elif not renderer_ok(kind, head.get('renderer', '')):
        problems.append(f'renderer {head.get("renderer")!r} is not the {kind} path')
    if ref:
        for s, r in sorted(ref['scenes'].items()):
            c = scenes.get(s)
            if c is None:
                problems.append(f'{s}: missing')
            elif r['status'] == 'pass':
                if c.get('status') != 'pass':
                    problems.append(f'{s}: {c.get("status")} (passes on 58) {str(c.get("reason", ""))[:160]}')
                elif r.get('sha256') and c.get('sha256') != r['sha256']:
                    problems.append(f'{s}: image hash differs from 58')
            elif c.get('status') == 'pass':
                warnings.append(f'{s}: passes now (failed on 58)')
            else:
                known.append(s)
        warnings += [f'{s}: not in the 58 reference' for s in scenes if s not in ref['scenes']]
    else:
        problems += [f'{s}: {c.get("status")}' for s, c in sorted(scenes.items()) if c.get('status') != 'pass']
        if not scenes:
            problems.append('no scenes')
    if res is not None:
        if res.get('status') != 'ok':
            problems.append(f'trial {res.get("status")}')
        if res.get('rc') not in (0, 1):
            problems.append(f'exit code {res.get("rc")} (crash or setup error)')
        problems += mapping_problems(res, uses)
        if (res.get('mesa') or {}).get('gpu-fault'):
            problems.append(f'gpu-fault: {res["mesa"]["gpu-fault"]} lines')
        if res.get('kernel_new_lines'):
            problems.append(f'{res["kernel_new_lines"]} new kernel stop lines')
    return {'status': 'regression' if problems else 'pass', 'problems': problems, 'warnings': warnings,
            'known_failures': known, 'renderer': (head or {}).get('renderer'),
            'scenes': {s: {'status': c.get('status'), 'sha256': c.get('sha256')} for s, c in scenes.items()}}


def eval_app(res, ref, digest, uses=()):
    problems = []
    if res.get('status') != 'ok':
        problems.append(f'trial {res.get("status")}')
    if res.get('verdict') != 'ok':
        problems.append('application result not ok (exit code, result line or a flat image)')
    want = sorted((ref or {}).get('pixel_sha256_16', {}))
    if digest is None:
        problems.append('no proof image')
    elif want and digest not in want:
        problems.append(f'pixel digest {digest} differs from 58 {want}')
    bref = (ref or {}).get('blender_digest_16')
    bd = ((res.get('blender') or {}).get('digest') or '')[:16]
    if bref and bd not in bref:
        problems.append(f'Blender render digest {bd or None} differs from 58 {bref}')
    problems += mapping_problems(res, uses)
    if (res.get('mesa') or {}).get('gpu-fault'):
        problems.append(f'gpu-fault: {res["mesa"]["gpu-fault"]} lines')
    if res.get('kernel_new_lines'):
        problems.append(f'{res["kernel_new_lines"]} new kernel stop lines')
    return {'status': 'regression' if problems else 'pass', 'problems': problems, 'pixel_digest': digest,
            'blender_digest': bd or None, 'reference': want}


def parse_mp(raw):
    if raw is None or len(raw) < 16:
        return None
    v, n = struct.unpack('<QQ', raw[-16:])
    return {'violations': v, 'samples': n}


def eval_tso(probe, mp_tso, mp_ctl):
    problems = []
    if not probe or probe.get('set_tso') != 0 or probe.get('get_after') != 1:
        problems.append('hardware TSO is not available through PR_SET_MEM_MODEL')
    if not mp_tso or mp_tso['samples'] <= 0:
        problems.append('TSO litmus produced no samples')
    elif mp_tso['violations']:
        problems.append(f'{mp_tso["violations"]} forbidden reorderings with hardware TSO')
    if not mp_ctl or mp_ctl['samples'] <= 0:
        problems.append('control litmus produced no samples')
    elif mp_ctl['violations'] == 0:
        problems.append('the STRONGMEM=0 control saw no reordering: the litmus is not sensitive here, or TSO is on '
                        'for every process')
    return {'status': 'regression' if problems else 'pass', 'problems': problems, 'probe': probe,
            'mp_tso': mp_tso, 'mp_control': mp_ctl}


def verdict_of(steps):
    st_ = {k: v.get('status') for k, v in steps.items()}
    safety = [v for v in steps.values() if v.get('status') == 'safety-stop']
    if safety:
        return 'safety-stop', safety[0].get('safety_kind') or 'unknown'
    if st_.get('S7') == 'regression':
        return 'safety-stop', 'kernel'
    if 'regression' in st_.values():
        return 'regression', None
    if {'refused', 'unavailable'} & set(st_.values()):
        return 'unavailable', None
    if {'no-reference', 'not-ready', 'skipped'} & set(st_.values()):
        return 'incomplete', None
    return ('pass' if steps else 'incomplete'), None


# ---------------------------------------------------------------------------------------------- references
REF58 = None


def ref58():
    global REF58
    if REF58 is None:
        REF58 = json.loads((REFS / 'ref58.json').read_text())
    return REF58


def find_ref(ctx, key, so_sha=None, refdir=None):
    """The latest passing 58 GPU record of step `key` on this userspace (same library hash for S2 cases)."""
    cands = [Path(refdir) / 'verdict.json'] if refdir else sorted(EVID.glob('*/verdict.json'))
    best = None
    for v in cands:
        if v.parent in (ctx.out, ctx.exclude):
            continue
        d = evidence_gate.read_json(v)
        if not isinstance(d, dict) or (not refdir and (d.get('gpu') is not True or d.get('build') != '58'
                or d.get('userspace') != ctx.fp or not evidence_gate.complete(d, v.parent.name))):
            continue
        s = (d.get('step_results') or {}).get(key)
        if not s or s.get('status') != 'pass':
            continue
        if so_sha and (s.get('driver') or {}).get('so_sha256') != so_sha:
            continue
        if best is None or d.get('finished', '') > best[0].get('finished', ''):
            best = (d, s, v.parent.name)
    if not best:
        return None
    d, s, run = best
    return {'run': run, 'build': d.get('build'), 'hashes': s.get('hashes'), 'statuses': s.get('statuses'),
            'params': s.get('params')}


def reference_rule(ctx, step, ref, key):
    if ctx.soft or step['status'] != 'pass' or key not in NEEDS_REF:
        return
    if ref is None:
        if ctx.build == '58':
            step.setdefault('notes', []).append('first passing 58 record: becomes the reference')
        else:
            step['status'] = 'no-reference'
            step['problems'].append('no passing 58 record of this step on this userspace: run it on 58 first')


# ---------------------------------------------------------------------------------------------- steps
def finish_step(ctx, sid, step):
    step['id'] = sid
    step.setdefault('problems', [])
    step.setdefault('warnings', [])
    step['exit'] = EXIT.get(step['status'], 6)
    ctx.steps[sid] = step
    d = ctx.out / sid
    d.mkdir(parents=True, exist_ok=True)
    dump(d / 'step.json', step)
    return step


def apply_safety(step, res):
    k = safety_kind(res)
    if k:
        step['status'] = 'safety-stop'
        step['safety_kind'] = k
        step['problems'].insert(0, f'safety stop: {res.get("status")}, {res.get("kernel_new_lines")} kernel lines')
        if res.get('kernel_tail'):
            step['kernel_tail'] = [scrub(l)[:300] for l in res['kernel_tail'][-20:]]


def run_s0(ctx, sid='S0'):
    r = limits().bounded_run([sys.executable, '-IB', str(ROOT / 'probe.py')], timeout=STEPS['S0']['timeout'])
    d = load_json_text(r['stdout'].decode('utf-8', 'replace'))
    rc = r['rc'] if r['status'] == 'ok' else None
    status = {0: 'pass', 1: 'regression', 2: 'unavailable'}.get(rc, 'unavailable')
    notes = [] if r['status'] == 'ok' else [f'probe {r["status"]} after {r["wall_s"]} s']
    failed = set((d or {}).get('failed') or [])
    if rc == 1 and failed == {'runtime.latest_gpu_run'}:
        # the only regression is an earlier failed GPU run of this build: the pins hold, so re-qualifying is allowed
        status, notes = 'pass', ['an earlier GPU run of this build failed; this run re-qualifies it']
    return finish_step(ctx, sid, {'status': status, 'probe_exit': rc, 'probe': d, 'notes': notes,
                                  'problems': [f'probe failed: {sorted(failed)}'] if status != 'pass' else []})


def load_json_text(t):
    try:
        return json.loads(t)
    except ValueError:
        return None


def run_s1(ctx, sid='S1', refdir=None):
    out = ctx.out / sid
    res = trial(ctx, out, [str(DRMPARAMS)], {}, binds=[ROOT / 'bin'], timeout=STEPS['S1']['timeout'])
    dump(out / 'meta.json', {'kind': 'drmparams'})
    return eval_s1(ctx, sid, out, res, refdir)


def eval_s1(ctx, sid, out, res, refdir=None):
    cur = evidence_gate.read_json(out / 'stdout.txt')
    ref = None if ctx.soft else find_ref(ctx, 'S1', refdir=refdir)
    ev = eval_drmparams(cur, ref and ref['params'], ctx.build, ref and ref['build'])
    if ev.get('reference'):
        ev['reference']['run'] = ref['run']
    step = dict(ev, trial=summ(res))
    if res.get('status') != 'ok' and ev['status'] == 'pass':
        step['status'] = 'regression'
        step['problems'].append(f'trial {res.get("status")}')
    apply_safety(step, res)
    reference_rule(ctx, step, ref, 'S1')
    return finish_step(ctx, sid, step)


def run_vkqual(ctx, sid, driver, size='smoke', validation=False, extra=(), as_driver=None, timeout=60, refkey=None):
    out = ctx.out / sid
    out.mkdir(parents=True, exist_ok=True)
    drv = ctx.drv[driver]
    exp_drv = ctx.drv[as_driver or driver]
    guard = driver_guard(ctx, driver)
    if not guard['ok']:
        step = finish_step(ctx, sid, {'status': 'refused', 'problems': guard['problems'], 'guard': guard,
                                      'driver': {'id': exp_drv['id'], 'mesa': exp_drv['mesa']}})
        write_receipt(ctx, sid, step, None)
        return step
    env = {'VK_DRIVER_FILES': str(drv['icd'])}
    binds = [ROOT / 'bin', PROFILES] + drv['binds']
    expect, uses = {'vulkan': str(exp_drv['so'])}, ('vulkan',)
    if driver == 'lvp':
        env['LP_NUM_THREADS'] = '1'
    if validation:
        layer = Path(json.loads((PROFILES / 'layers/VkLayer_khronos_validation.json').read_text())['layer']['library_path'])
        env.update(VK_LAYER_PATH=str(PROFILES / 'layers'), VK_INSTANCE_LAYERS='VK_LAYER_KHRONOS_validation',
                   VK_LAYER_VALIDATE_SYNC='1', VK_KHRONOS_VALIDATION_LOG_FILENAME='/dev/stderr')
        binds.append(VVL)
        expect['layer'] = str(layer)
        uses = ('vulkan', 'layer')
    argv = ['/usr/bin/nice', '-n', '19' if ctx.soft else '10', str(VKQUAL), '--size', size, '--timeout-ms', '5000',
            *extra]
    res = trial(ctx, out, argv, env, binds=binds, timeout=timeout, uses=uses, expect=expect, client_match='vkqual')
    meta = {'driver': as_driver or driver, 'size': size, 'validation': validation, 'uses': list(uses),
            'refkey': refkey or sid, 'argv': ['nice', '-n', argv[2], 'vkqual', *argv[4:]], 'env': env, 'guard': guard}
    dump(out / 'meta.json', meta)
    return eval_s2(ctx, sid, out, res, meta)


def eval_s2(ctx, sid, out, res, meta, refdir=None):
    drv = ctx.drv[meta['driver']]
    text, t_info = limits().read_bounded(out / 'stdout.txt')
    err, e_info = limits().read_bounded(out / 'stderr.txt')
    ref = None if ctx.soft else find_ref(ctx, meta['refkey'], so_sha=drv['sha'], refdir=refdir)
    ev = eval_vkqual(text, res, drv, meta['size'], ref=ref, validation=meta['validation'], stderr=err,
                     uses=tuple(meta['uses']))
    ev['problems'] += output_problems(stdout=t_info, stderr=e_info)
    ev['status'] = 'regression' if ev['problems'] and ev['status'] == 'pass' else ev['status']
    same = ctx.steps.get(meta['refkey']) if meta['refkey'] != sid else None
    if same and same.get('status') == 'pass':      # repeat inside one run: determinism
        mism = [f'{s}: {ev["hashes"].get(s)} != {same["hashes"][s]} earlier in this run'
                for s in VK_SCENES if same['hashes'].get(s) and ev['hashes'].get(s) != same['hashes'][s]]
        ev['problems'] += mism
        ev['status'] = 'regression' if ev['problems'] else ev['status']
    dev = ev.get('device') or {}
    m = (res.get('mapping') or {}) if isinstance(res.get('mapping'), dict) else {}
    step = dict(ev, trial=summ(res), guard=meta.get('guard'),
                driver={'id': drv['id'], 'mesa': drv['mesa'], 'so_path': tilde(drv['so']),
                        'so_sha256': (meta.get('guard') or {}).get('so_sha256'),
                        'icd_sha256': (meta.get('guard') or {}).get('icd_sha256'),
                        'device': dev.get('device'), 'driver_info': dev.get('driver_info'),
                        'mapped': bool((m.get('vulkan') or {}).get('mapped')),
                        'other_vulkan_drivers_mapped': [tilde(x) for x in (m.get('vulkan') or {}).get('other', [])]},
                workload={'tool_sha256': sha(VKQUAL), 'argv': meta['argv'],
                          'env': {k: tilde(v) for k, v in meta['env'].items()},
                          'layers': ['VK_LAYER_KHRONOS_validation'] if meta['validation'] else [], 'applications': []})
    apply_safety(step, res)
    reference_rule(ctx, step, ref, meta['refkey'] if meta['refkey'] in NEEDS_REF else sid)
    step = finish_step(ctx, sid, step)
    write_receipt(ctx, sid, step, res)
    return step


def write_receipt(ctx, sid, step, res):
    if not sid.startswith('S2-') or ctx.soft:
        return
    r = {'schema': 'bridge79.s2.receipt/1', 'case': sid, 'run': ctx.out.name, 'build': ctx.build,
         'kernel_release': os.uname().release, 'userspace_fingerprint': ctx.fp,
         'driver': step.get('driver'), 'guard': {'ok': (step.get('guard') or {}).get('ok', False),
                                                 'problems': (step.get('guard') or {}).get('problems', [])},
         'workload': step.get('workload'), 'scenes': step.get('scenes', {}), 'reference': step.get('reference'),
         'safety': {'trial_status': (res or {}).get('status'), 'kernel_new_lines': (res or {}).get('kernel_new_lines'),
                    'C_start': (res or {}).get('C_start'), 'C_max': (res or {}).get('C_max'),
                    'wall_s': (res or {}).get('wall_s')},
         'problems': step.get('problems', []), 'status': step['status'], 'exit': EXIT.get(step['status'], 6)}
    dump(ctx.out / sid / 'receipt.json', r)


def run_glmatrix(ctx, sid, kind, scenes=None, corrupt=False):
    gfx = lab()
    out = ctx.out / sid
    (out / 'img').mkdir(parents=True, exist_ok=True)
    if sha(GLMATRIX) != GLMATRIX_SHA:
        return finish_step(ctx, sid, {'status': 'unavailable', 'problems': ['glmatrix binary differs from b7ce5a8e']})
    if kind == 'soft':
        env = dict(GALLIUM_DRIVER='zink', LIBGL_ALWAYS_SOFTWARE='1', LP_NUM_THREADS='1',
                   MESA_SHADER_CACHE_DISABLE='true', VK_DRIVER_FILES=str(PROFILES / 'lvp_icd.json'))
        binds, expect, uses, renderer = [LVP, PROFILES], None, (), 'llvmpipe'
    else:
        env, expect, binds = gfx.profile('sys', kind)
        uses = ('gl', 'vulkan') if kind == 'zink' else ('gl',)
        renderer = 'zink' if kind == 'zink' else 'G17C'
    argv = ['/usr/bin/nice', '-n', '19' if ctx.soft else '10', str(GLMATRIX), '--timeout', '20', '--dump',
            str(out / 'img'), '--require-renderer', renderer]
    argv += ['--scene', scenes] if scenes else []
    argv += ['--corrupt'] if corrupt else []
    res = trial(ctx, out, argv, env, binds=list(binds), timeout=STEPS['S3-zink']['timeout'], uses=uses,
                expect=expect, client_match='glmatrix')
    dump(out / 'meta.json', {'kind': kind, 'uses': list(uses)})
    return eval_s3(ctx, sid, out, res, kind, uses)


def eval_s3(ctx, sid, out, res, kind, uses):
    ref = None if kind == 'soft' else ref58()['glmatrix'][kind]
    text, t_info = limits().read_bounded(out / 'stdout.txt')
    ev = eval_glmatrix(text, res, kind, ref, uses=tuple(uses))
    ev['problems'] += output_problems(stdout=t_info)
    ev['status'] = 'regression' if ev['problems'] and ev['status'] == 'pass' else ev['status']
    step = dict(ev, trial=summ(res), reference_source='refs/ref58.json' if ref else None)
    apply_safety(step, res)
    return finish_step(ctx, sid, step)


def run_app(ctx, sid, cfg):
    gfx, apps = lab(), lab_apps()
    root = ctx.out / sid
    root.mkdir(parents=True, exist_ok=True)
    orig = gfx.trial

    def clamped(*a, **kw):
        kw['timeout'] = min(kw.get('timeout', 150), max(1.0, ctx.remaining() - 3))
        return orig(*a, **kw)
    gfx.trial = clamped
    try:
        res = apps.run(root, 'run', cfg, n=1200, samples=48)
    finally:
        gfx.trial = orig
    return eval_s45(ctx, sid, root, res, cfg)


def eval_s45(ctx, sid, root, res, cfg):
    proof = root / 'run/proof.png'
    digest = pixel_digest(proof) if proof.is_file() else None
    # apps.run verifies the libraries of the API the application uses (gl for Compatibility and Blender OpenGL,
    # vulkan otherwise); check exactly those, and fail when none were verified at all
    m = res.get('mapping')
    uses = tuple(m) if isinstance(m, dict) and m else ('gl' if 'compat' in cfg or 'gl' in cfg.split(':')[-1] else 'vulkan',)
    ev = eval_app(res, ref58()['apps'].get(cfg), digest, uses=uses)
    step = dict(ev, cfg=cfg, trial=summ(res), reference_source='refs/ref58.json')
    apply_safety(step, res)
    return finish_step(ctx, sid, step)


def run_tso(ctx, sid='S6-tso', with_litmus=True):
    out = ctx.out / sid
    out.mkdir(parents=True, exist_ok=True)
    bad = [tilde(p) for p, h in X86_SHA.items() if not p.is_file() or sha(p) != h]
    if bad:
        return finish_step(ctx, sid, {'status': 'unavailable', 'problems': ['changed or missing: ' + ', '.join(bad)]})
    r = limits().bounded_run([str(TSO_PROBE)], timeout=5, cap=64 * 1024)
    probe = load_json_text(r['stdout'].decode('utf-8', 'replace').strip()) if r['status'] == 'ok' else None
    mp = {}
    trials = {}
    if with_litmus:
        base = {'BOX64_DYNACACHE': '0', 'BOX64_NOBANNER': '1', 'BOX64_LOG': '0'}
        for name, env in (('control', dict(base)), ('tso', dict(base, LD_PRELOAD=str(TSO_PRELOAD)))):
            d = out / f'mp-{name}'
            res = trial(ctx, d, [str(BOX64), str(MP)], env, binds=[BOX64_DIR], timeout=40, gpu=False)
            trials[name] = summ(res)
            mp[name] = parse_mp(evidence_gate.read_bytes(d / 'stdout.txt', 1 << 20)) if res.get('status') == 'ok' else None
    ev = eval_tso(probe, mp.get('tso'), mp.get('control')) if with_litmus else \
        {'status': 'pass' if probe and probe.get('get_after') == 1 else 'regression', 'problems': [], 'probe': probe}
    step = dict(ev, trials=trials)
    for res in trials.values():
        if res.get('status') not in ('ok', None):
            apply_safety(step, res)
    return finish_step(ctx, sid, step)


def run_s7(ctx, before, watch, sid='S7'):
    after = kernel_snapshot()
    new_all, new_err = new_lines(before[0], after[0]), new_lines(before[1], after[1])
    stops = [l for l in new_all if KSTOP.search(l) and not benign(l)] + \
        ['ERR ' + l for l in new_err if not benign(l)]
    watched = [l for l in (watch.lines if watch else []) if l['stop']]
    step = {'status': 'regression' if stops or watched else 'pass', 'new_kernel_lines': len(new_all),
            'stop_lines': [scrub(l)[:300] for l in stops[:50]], 'watch_stop_lines': watched[:50],
            'known_benign_lines': sum(1 for l in new_all if benign(l)),
            'other_new_lines': len([l for l in new_all if not KSTOP.search(l) and not benign(l)]),
            'problems': [f'{len(stops) or len(watched)} new kernel stop lines'] if stops or watched else []}
    short = [s for s in (getattr(x, 'status', 'ok') for x in (*before, *after)) if s != 'ok']
    if not short and any(b[:len(a)] != a for a, b in zip(before, after)):
        short.append('journal rotated')
    if getattr(watch, 'incomplete', False):
        short.append('watch interrupted')
    if short and step['status'] == 'pass':
        step['status'] = 'unavailable'
        step['problems'].append(f'kernel journal read: {short[0]}; new lines may be missing')
    return finish_step(ctx, sid, step)


def run_step(ctx, sid):
    spec = STEPS[sid]
    try:
        k = spec['kind']
        if k == 'probe':
            return run_s0(ctx, sid)
        if k == 'drmparams':
            return run_s1(ctx, sid)
        if k == 'vkqual':
            return run_vkqual(ctx, sid, spec['driver'], spec['size'], spec.get('validation', False),
                              timeout=spec['timeout'], refkey=spec.get('ref'))
        if k == 'glmatrix':
            return run_glmatrix(ctx, sid, spec['gl'])
        if k == 'app':
            return run_app(ctx, sid, spec['cfg'])
        if k == 'tso':
            return run_tso(ctx, sid)
        raise RuntimeError('unknown step kind ' + k)
    except Exception as e:      # an internal error is never a pass
        return finish_step(ctx, sid, {'status': 'unavailable', 'problems': [f'{type(e).__name__}: {tilde(e)}'[:300]]})


# ---------------------------------------------------------------------------------------------- run records
def tool_hashes():
    out = {}
    for p in (ROOT / 'qual.py', ROOT / 'probe.py', VKQUAL, DRMPARAMS, GLMATRIX, ROOT / 'refs/ref58.json',
              ROOT / 'tools/b79limits.py', ROOT / 'tools/b79evidence.py'):
        try:
            out[tilde(p)] = sha(p)
        except OSError:
            out[tilde(p)] = None
    return out


def write_verdict(ctx, subset):
    for sid, step in ctx.steps.items():         # every planned S2 case leaves a receipt, run or not
        if sid.startswith('S2-') and not (ctx.out / sid / 'receipt.json').exists():
            step.setdefault('driver', {'id': STEPS.get(sid, {}).get('driver')})
            write_receipt(ctx, sid, step, None)
    verdict, kind = verdict_of(ctx.steps)
    if not ctx.soft and limits().ENDED and not limits().CONTAINED:
        verdict, kind = 'safety-stop', limits().ENDED['ended']['reason']
    if not ctx.soft and verdict == 'pass' and set(ctx.steps) != set(PLANS[subset]):
        verdict = 'incomplete'
    record = limits().record()
    if not ctx.soft and verdict == 'pass' and (
            not record or record.get('state') != 'contained' or record.get('problems') != []
            or record.get('sample_problem') or not record.get('end')):
        verdict, kind = 'safety-stop', 'resources'
    v = {'schema': 1, 'tool': 'bridge79/graphics/qual.py', 'subset': subset, 'build': ctx.build,
         'release': os.uname().release, 'linux': ctx.pins['kernels'].get(ctx.build, {}).get('linux'),
         'userspace': ctx.fp, 'gpu': not ctx.soft, 'started': ctx.started,
         'finished': dt.datetime.now().isoformat(timespec='seconds'), 'verdict': verdict, 'safety_kind': kind,
         'exit': EXIT[verdict], 'steps': len(ctx.steps),
         'passed': sum(1 for s in ctx.steps.values() if s.get('status') == 'pass'),
         'status_by_step': {k: s.get('status') for k, s in ctx.steps.items()},
         'step_results': ctx.steps, 'tools': tool_hashes(),
         'guards': {'start_below_C': START_C, 'stop_above_C': STOP_C, 'foreign_gpu_ms_s_below': FOREIGN_MS,
                    'lock': '/run/user/1000/eyelinux-v10.lock (non-blocking)', 'deadline': ctx.deadline,
                    'limits': limits().LIMITS, 'containment': record}}
    a, b = ctx.steps.get('S2-sys'), ctx.steps.get('S2-d14')
    if a and b and a.get('hashes') and b.get('hashes'):
        v['cross_driver_equal_scenes'] = sorted(s for s in VK_SCENES if a['hashes'].get(s) and
                                                a['hashes'].get(s) == b['hashes'].get(s))
    dump(ctx.out / 'verdict.json', v)
    if not ctx.soft and subset == 's2-d14' and verdict != 'pass':
        write_pointer(ctx.out, v)
    return v


def write_pointer(run, v):
    rec = run / 'S2-d14/receipt.json'
    if rec.is_file():
        dump(EVID / f'LATEST-s2d14-{v["build"]}.json',
             {'schema': 'bridge79.pointer/1', 'run': run.name, 'receipt': str(rec.relative_to(ROOT.parents[1])),
              'receipt_sha256': sha(rec), 'status': v['verdict'], 'finished': v['finished']})


def complete_scope(end, run):
    """Only the parent can confirm that the worker actually exited cleanly after writing its result."""
    v = evidence_gate.read_json(run / 'verdict.json')
    if not isinstance(v, dict):
        return False
    c = (v.get('guards') or {}).get('containment')
    ent = end.get('entry') or {}
    if (end.get('state') != 'finished' or end.get('rc') != 0 or end.get('outer_killed') is not False
            or end.get('result') not in (None, '', 'success') or end.get('unit') != ent.get('unit')
            or not isinstance(c, dict) or 'clean_exit' in c
            or any(c.get(k) != ent.get(k) for k in ('unit', 'stamp', 'pid', 'outer_pid', 'start', 'caps'))):
        return False
    c['clean_exit'] = True
    if not evidence_gate.complete(v, run.name):
        return False
    dump(run / 'verdict.json', v)
    if v['subset'] == 's2-d14':
        write_pointer(run, v)
    print(json.dumps({'run': tilde(run), 'verdict': v['verdict'], 'safety_kind': v['safety_kind'],
                      'exit': v['exit'], 'status_by_step': v['status_by_step']}, indent=1))
    return True


def wait_ready(ctx, max_wait=30):
    gfx = lab()
    t0 = time.monotonic()
    while True:
        s = gfx.sense()
        fg, per = gfx.foreign_gpu(1.0)
        ok = s['ac'] == 1 and s['C'] < START_C and fg < FOREIGN_MS
        state = {'ready': ok, 'C': s['C'], 'ac': s['ac'], 'foreign_gpu_ms_s': round(fg, 1),
                 'foreign': sorted({k.split(':')[0] for k in per}), 'waited_s': round(time.monotonic() - t0, 1)}
        if ok or time.monotonic() - t0 > max_wait or ctx.remaining() < 20:
            return state
        time.sleep(3)


def parse_until(argv):
    if '--until' not in argv:
        return None
    v = argv[argv.index('--until') + 1]
    now = dt.datetime.now()
    try:
        t = dt.datetime.fromisoformat(v) if 'T' in v or '-' in v else \
            dt.datetime.combine(now.date(), dt.time.fromisoformat(v))
    except ValueError:
        return None
    return t.timestamp()


def gpu_outer(argv, subset, build, pins, plan, need, until):
    """Direct entry of `gpu`: run this same command inside its own cgroup v2 scope and wait. The scoped runner prints
    its own output. This process prints only when no scope could be established (refused, exit 2), when another
    contained run is still active (not-ready, exit 6), or when the scope ended the runner (memory, runtime): then it
    writes the verdict and receipts the runner could not."""
    lim = limits()
    stamp = time.strftime('%Y%m%d-%H%M%S')
    try:
        caps = lim.plan_caps(subset, plan, STEPS, need, until)
        unit = lim.unit_name(build, subset, stamp, lim.HOST.pid())
        slice_ = lim.slice_from_env()
    except lim.ContainmentError as e:
        print(json.dumps({'verdict': 'refused', 'exit': 2, 'error': f'containment: {e}'}))
        return 2
    stop, parent = lim.before_scope(unit)
    if stop:
        print(json.dumps(stop))
        return stop['exit']
    inner = [lim.HOST.python, '-IB', str(Path(__file__).resolve()), 'gpu', *argv]
    end = lim.run_scoped(unit, caps, inner, lim.entry_path(EVID, unit), stamp, slice_, parent)
    if end['state'] == 'not-established':
        print(json.dumps({'verdict': 'refused', 'exit': 2, 'error': 'containment: ' + end['error'], 'unit': unit}))
        return 2
    if end['state'] == 'refused':            # the runner printed its refusal
        return 2
    if end['state'] in ('finished', 'runner-exited'):
        if end['rc'] == 0:
            run = EVID / f'{build}-{subset}-{stamp}'
            if not complete_scope(end, run):
                print(json.dumps({'verdict': 'unavailable', 'exit': 2, 'error': 'no complete scope receipt'}))
                return 2
        return end['rc']
    return scope_ended(end, subset, build, pins, plan, until, stamp)


def scope_ended(end, subset, build, pins, plan, until, stamp):
    """The scope ended the runner: finish its record as a safety stop of kind memory, timeout or killed."""
    run = EVID / f'{build}-{subset}-{stamp}'
    lim = limits()
    lim.ENDED = dict(end.get('entry') or {}, ended={k: end.get(k) for k in ('state', 'reason', 'result', 'rc',
                                                                           'wall_s', 'outer_killed')})
    owner = lim.read_entry(run / 'owner.json')
    # A previous run may have the same second-resolution stamp. Never alter another run's record.
    if not owner or owner.get('unit') != end['unit'] or owner.get('pid') != lim.ENDED.get('pid'):
        print(json.dumps({'verdict': 'safety-stop', 'exit': 5, 'safety_kind': end['reason'],
                          'error': 'scope ended without a private evidence directory'}))
        return 5
    v = write_verdict(scope_record(end, run, build, pins, plan, until), subset)
    print(json.dumps({'run': tilde(run), 'verdict': v['verdict'], 'safety_kind': v['safety_kind'], 'exit': v['exit'],
                      'status_by_step': v['status_by_step']}, indent=1))
    return v['exit']


def scope_record(end, run, build, pins, plan, until):
    """Steps the runner recorded stay; the first missing one is the safety stop, the rest were not started."""
    ctx = Ctx(run, build, pins, soft=False, deadline=until - 2)
    ctx.started = (end.get('entry') or {}).get('started') or ctx.started
    caps = end['caps']
    why = (f'scope {end["unit"]} ended the runner ({end["reason"]}; systemd result {end["result"]}, exit {end["rc"]}, '
           f'{end["wall_s"]} s; caps {caps["memory_max"]} B, {caps["tasks_max"]} tasks, {caps["runtime_s"]} s)')
    first = True
    for sid in plan:
        s = evidence_gate.read_json(run / sid / 'step.json')
        if isinstance(s, dict) and s.get('id') == sid:
            ctx.steps[sid] = s
        elif first:
            finish_step(ctx, sid, {'status': 'safety-stop', 'safety_kind': end['reason'], 'problems': [why]})
            first = False
        else:
            finish_step(ctx, sid, {'status': 'skipped', 'problems': [f'not started: {why}']})
    return ctx


def cmd_gpu(argv):
    subset = argv[0] if argv else ''
    if subset not in PLANS:
        print(__doc__)
        return 2
    until = parse_until(argv)
    if until is None:
        print(json.dumps({'verdict': 'unavailable', 'exit': 2, 'error': '--until HH:MM[:SS] is required (slot end)'}))
        return 2
    only = set(argv[argv.index('--steps') + 1].split(',')) if '--steps' in argv else None
    pins = load_pins()
    build = build_of(pins)
    if build is None:
        print(json.dumps({'verdict': 'unavailable', 'exit': 2, 'error': f'kernel {os.uname().release} is not pinned'}))
        return 2
    plan = [s for s in PLANS[subset] if only is None or s in only or s in ('S0', 'S7')]
    need = plan_bound(plan)
    if until - time.time() < need:
        print(json.dumps({'verdict': 'not-ready', 'exit': 6, 'error': f'the slot ends in {until - time.time():.0f} s; '
                          f'plan {subset} needs {need} s'}))
        return 6
    lim = limits()
    if not lim.HOST.environ.get('B79G_SCOPE'):     # direct entry: the whole runner goes into its own scope first
        return gpu_outer(argv, subset, build, pins, plan, need, until)
    held = lim.contain_inner(lim.HOST.environ['B79G_SCOPE'], build, subset, plan, STEPS, need, until, EVID)
    if not held['ok']:                              # verified before any device, the lease or the lab harness
        print(json.dumps({'verdict': 'refused', 'exit': 2, 'error': 'containment: ' + '; '.join(held['problems'][:4]),
                          'unit': held.get('unit')}))
        return 2
    pre = lim.preflight(EVID)
    if pre['problems']:
        print(json.dumps({'verdict': 'not-ready', 'exit': 6, 'error': '; '.join(pre['problems']), 'limits': pre}))
        return 6
    gfx = lab()
    lock = gfx.SharedLock()
    try:
        lock.acquire(max_wait=0)
    except RuntimeError:
        print(json.dumps({'verdict': 'not-ready', 'exit': 6, 'error': 'shared GPU lock busy'}))
        return 6
    stamp = held['stamp']
    ctx = Ctx(EVID / f'{build}-{subset}-{stamp}', build, pins, soft=False, deadline=until - 2)
    Guard = _LAB['Guard']
    watch = None
    try:
        try:
            ctx.out.mkdir(mode=0o700, parents=True, exist_ok=False)
            lim.write_entry(ctx.out / 'owner.json', {'unit': held['unit'], 'pid': held['pid']})
        except OSError:
            print(json.dumps({'verdict': 'refused', 'exit': 2, 'error': 'no fresh evidence directory'}))
            return 2
        before = kernel_snapshot()
        stop = 'missing kernel journal' if any(getattr(x, 'status', 'ok') != 'ok' for x in before) else None
        if not stop:
            watch = KernelWatch().begin()
        Guard.soft, Guard.kernel, Guard.deadline = False, watch, ctx.deadline
        for sid in plan:
            if sid == 'S7':
                continue
            spec = STEPS[sid]
            if stop is None and watch.hit:
                stop = 'kernel line: ' + watch.hit[:120]
            if stop is None and ctx.remaining() < spec['expected'] + 5:
                stop = 'slot end'
            if stop:
                finish_step(ctx, sid, {'status': 'skipped', 'problems': [f'not started: {stop}']})
                continue
            ready = None
            if spec['gpu']:
                try:
                    ready = wait_ready(ctx)
                except (OSError, ValueError, KeyError) as e:
                    ready = {'ready': False, 'error': f'{type(e).__name__}: {e}'[:200]}
                if not ready['ready']:
                    finish_step(ctx, sid, {'status': 'not-ready', 'ready': ready,
                                           'problems': ['not ready: AC, temperature or foreign GPU use']})
                    stop = 'not ready'
                    continue
            print(f'{time.strftime("%H:%M:%S")} {sid} ...', flush=True)
            step = run_step(ctx, sid)
            step['ready'] = ready
            finish_step(ctx, sid, step)
            print(f'{time.strftime("%H:%M:%S")} {sid} {step["status"]} {step.get("problems", [])[:3]}', flush=True)
            if step['status'] == 'safety-stop':
                stop = f'safety stop in {sid} ({step.get("safety_kind")})'
            elif sid == 'S0' and step['status'] != 'pass':
                stop = 'S0: the system differs from the pins'
        finish_step(ctx, 'S7', run_s7(ctx, before, watch))
    finally:
        if watch:
            watch.close()
        Guard.kernel = Guard.deadline = None
        lock.release()
    final = limits().observe_end()
    if final and (getattr(watch, 'incomplete', False) or getattr(watch, 'hit', None)):
        final['problems'].append('late kernel stop line or interrupted journal watch')
    v = write_verdict(ctx, subset)
    if v['exit'] == 0:
        return 0  # the parent publishes success only after it observes a clean exit
    print(json.dumps({'run': tilde(ctx.out), 'verdict': v['verdict'], 'safety_kind': v['safety_kind'], 'exit': v['exit'],
                      'status_by_step': v['status_by_step']}, indent=1))
    return v['exit']


def cmd_compare(argv):
    """Re-evaluate RUN's raw outputs (against REF, a run directory, or the default references)."""
    if not argv:
        print(__doc__)
        return 2
    run = Path(argv[0])
    run = run if run.is_absolute() or run.exists() else EVID / argv[0]
    v = load_json(run / 'verdict.json')
    if not v:
        print(json.dumps({'verdict': 'unavailable', 'exit': 2, 'error': 'no verdict.json'}))
        return 2
    refdir = Path(argv[1]) if len(argv) > 1 else None
    if refdir and not refdir.exists():
        refdir = EVID / argv[1]
    pins = load_pins()
    ctx = Ctx(run, v['build'], pins, soft=not v.get('gpu'))
    ctx.out, ctx.exclude = run / '.compare', run      # never its own reference; writes only below the run
    ctx.out.mkdir(exist_ok=True)
    ctx.fp = v.get('userspace')
    results = {}
    for sid, old in v.get('step_results', {}).items():
        d = run / sid
        res = load_json(d / 'result.json') or {}
        meta = load_json(d / 'meta.json')
        if meta and 'refkey' in meta and res:
            meta.setdefault('guard', old.get('guard'))
            s = eval_s2(ctx, sid, d, res, meta, refdir=refdir)
        elif meta and meta.get('kind') == 'drmparams' and res:
            s = eval_s1(ctx, sid, d, res, refdir=refdir)
        elif meta and meta.get('kind') in ('zink', 'native', 'soft') and res:
            s = eval_s3(ctx, sid, d, res, meta['kind'], meta['uses'])
        elif old.get('cfg'):
            s = eval_s45(ctx, sid, d, load_json(d / 'run/result.json') or {}, old['cfg'])
        else:
            s = old
        results[sid] = {'status': s.get('status'), 'was': old.get('status'), 'problems': s.get('problems', [])[:8],
                        'reference': (s.get('reference') or {}).get('run') if isinstance(s.get('reference'), dict)
                        else s.get('reference_source')}
    verdict, kind = verdict_of({k: {'status': r['status']} for k, r in results.items()})
    print(json.dumps({'run': run.name, 'ref': str(refdir) if refdir else 'default', 'verdict': verdict,
                      'exit': EXIT[verdict], 'steps': results}, indent=1))
    return EXIT[verdict]


def cmd_plan(argv):
    subset = argv[0] if argv else 'smoke'
    if subset not in PLANS:
        print(__doc__)
        return 2
    plan = PLANS[subset]
    print(json.dumps({'subset': subset, 'bound_s': plan_bound(plan),
                      'gpu_steps': [s for s in plan if STEPS[s]['gpu']],
                      'steps': [{'id': s, 'gpu': STEPS[s]['gpu'], 'expected_s': STEPS[s]['expected'],
                                 'timeout_s': STEPS[s]['timeout'], 'what': STEPS[s]['what'], 'pass': STEPS[s]['rule']}
                                for s in plan],
                      'guards': f'lock without waiting; each GPU step starts on AC below {START_C:.0f} C with foreign GPU '
                                f'use below {FOREIGN_MS:.0f} ms/s and before --until; stop at {STOP_C:.0f} C, battery, '
                                'slot end, step timeout or a new kernel stop line (exit 5)'}, indent=1))
    return 0


REF58_TEXT = """# Build 58 reference commands (run from summit/, on 7.3.0-1-58-ARCH, inside a granted GPU slot).
# Static checks first; they open no device and can run at any time:
python3 -IB bridge79/graphics/probe.py                          # exit 0 expected
python3 -IB bridge79/graphics/qual.py d14-guard                  # exit 0: the Dec 14 driver is the pinned one
python3 -IB bridge79/graphics/qual.py plan smoke                 # bound about 2 min
# GPU (each takes the shared lock without waiting; --until is the slot end):
python3 -IB bridge79/graphics/qual.py gpu s2-d14 --until HH:MM:SS   # S0, S2-sys, S2-d14, S7: about 1 min
python3 -IB bridge79/graphics/qual.py gpu smoke --until HH:MM:SS    # S0-S7 on the system driver: about 2-3 min
# Results: bridge79/graphics/evidence/runs/58-<subset>-<stamp>/verdict.json and S2-*/receipt.json;
# evidence/runs/LATEST-s2d14-58.json points at the d14 receipt. The first passing 58 records become the references
# that the same commands on 79 compare against (S1 and S2 have no other 58 GPU baseline).
"""


def cmd_cpu(argv):
    import cpufix
    return cpufix.main(sys.modules[__name__], argv)


def main(argv):
    cmd, rest = (argv[0], argv[1:]) if argv else ('', [])
    if cmd == 'plan':
        return cmd_plan(rest)
    if cmd == 'gpu':
        return cmd_gpu(rest)
    if cmd == 'compare':
        return cmd_compare(rest)
    if cmd == 'cpu':
        sys.path.insert(0, str(ROOT / 'tools'))
        return cmd_cpu(rest)
    if cmd == 'd14-guard':
        g = d14_guard(load_pins())
        print(json.dumps(g, indent=1, sort_keys=True))
        return 0 if g['ok'] else 2
    if cmd == 'ref58':
        print(REF58_TEXT, end='')
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
