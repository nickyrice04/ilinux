#!/usr/bin/python3 -IB
"""Isolated per-process launch of a private Mesa build (nothing installed, no global state touched).

  launch.py run VARIANT MODE [options] -- ARGV...   run ARGV in the sandbox, then verify its routing
  launch.py env VARIANT MODE [--chip C]             print the sandbox environment
  launch.py probe VARIANT [--mixed]                 routing probe (python ctypes: glvnd libEGL loads the vendor
                                                    library and reports client extensions; opens no device)

  VARIANT  stock | cand        private builds in out/<variant> (inventory-verified before every launch)
           system              negative control: the installed Mesa, no private routing (probe mode only)
  MODE     probe               no device node, no shim: loader routing only
           shim                no device node; the variant's own asahi drm-shim is LD_PRELOADed with
                               ASAHI_SHIM_CHIP (default g17s-kernel: the M5 Pro as the G17 kernel presents it,
                               with the M5 submission gate). CPU only; results are "shim, not hardware".
           gpu                 /dev/dri/renderD128 only; refused unless windows.json grants a GPU slot, the shared
                               GPU lock is free (taken for the run), the Mac is on AC and below 60 C
  options  --chip CHIP  --run DIR  --timeout S  --bind HOST[:SANDBOX]  --env K=V  --lib SANDBOX_DIR  --mixed

Sandbox (bwrap, every namespace unshared, so no network; capabilities dropped): host /usr read-only,
/etc/ld.so.cache only, tmpfs /tmp with a private HOME and XDG dirs, out/<variant> read-only at
/opt/glfix/<variant>, the run directory at /run/glfix, a generated EGL vendor file at
/etc/glfix/50_glfix_<variant>.json. Environment cleared, then:

  __EGL_VENDOR_LIBRARY_FILENAMES=/etc/glfix/50_glfix_<v>.json   (library_path: absolute private libEGL_mesa)
  __GLX_VENDOR_LIBRARY_NAME=mesa
  LD_LIBRARY_PATH=/opt/glfix/<v>/usr/lib[:--lib dirs]            (NEEDED libgallium/libgbm resolve privately)
  LIBGL_DRIVERS_PATH=/opt/glfix/<v>/usr/lib/dri   GBM_BACKENDS_PATH=/opt/glfix/<v>/usr/lib/gbm
  DRIRC_CONFIGDIR=/opt/glfix/<v>/usr/share/drirc.d   MESA_SHADER_CACHE_DISABLE=true
  LD_DEBUG=libs LD_DEBUG_OUTPUT=/run/glfix/ld/ld                 (verified afterwards by route.py)

--mixed (negative control): the private vendor file but no LD_LIBRARY_PATH, so the private libEGL_mesa pulls
in the installed libgallium through the shared soname; route.py must reject it.
"""
import fcntl
import json
import os
import subprocess as sp
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import inventory  # noqa: E402
import route  # noqa: E402

SHARED_LOCK = Path('/run/user/1000/eyelinux-v10.lock')   # summit/graphics/src/lab/gfx.py convention
CHIPS = ('g17s-kernel', 'g17s', 'g17d', 'g17s-task')     # M5 identities in d1c's asahi_noop.c
PROBE = ('import ctypes, json\n'
         'egl = ctypes.CDLL("libEGL.so.1")\n'
         'egl.eglQueryString.restype = ctypes.c_char_p\n'
         'egl.eglQueryString.argtypes = [ctypes.c_void_p, ctypes.c_int]\n'
         'ext = (egl.eglQueryString(None, 0x3055) or b"").decode()\n'
         'open("/run/glfix/maps-probe.txt", "w").write(open("/proc/self/maps").read())\n'
         'print(json.dumps({"client_extensions": ext.split()}))\n')


def sandbox_root(variant):
    return f'{route.SANDBOX_ROOT}/{variant}'


def vendor_json(variant):
    return {'file_format_version': '1.0.0',
            'ICD': {'library_path': f'{sandbox_root(variant)}/usr/lib/libEGL_mesa.so.0'}}


def environment(variant, mode, chip='g17s-kernel', libs=(), extra=None, mixed=False, ld_debug=True):
    env = dict(PATH='/usr/bin', LANG='C.UTF-8', LC_ALL='C.UTF-8', TZ='UTC', HOME='/tmp/home',
               XDG_CACHE_HOME='/tmp/home/.cache', XDG_CONFIG_HOME='/tmp/home/.config',
               XDG_DATA_HOME='/tmp/home/.local/share', XDG_RUNTIME_DIR='/tmp/xdg', MESA_SHADER_CACHE_DISABLE='true')
    if variant != 'system':
        r = sandbox_root(variant)
        env.update(__EGL_VENDOR_LIBRARY_FILENAMES=f'/etc/glfix/50_glfix_{variant}.json', __GLX_VENDOR_LIBRARY_NAME='mesa',
                   LIBGL_DRIVERS_PATH=f'{r}/usr/lib/dri', GBM_BACKENDS_PATH=f'{r}/usr/lib/gbm',
                   DRIRC_CONFIGDIR=f'{r}/usr/share/drirc.d')
        if not mixed:
            env['LD_LIBRARY_PATH'] = ':'.join([f'{r}/usr/lib', *libs])
        elif libs:
            env['LD_LIBRARY_PATH'] = ':'.join(libs)
        if mode == 'shim':
            env.update(LD_PRELOAD=f'{r}/usr/lib/libasahi_noop_drm_shim.so', ASAHI_SHIM_CHIP=chip)
    elif libs:
        env['LD_LIBRARY_PATH'] = ':'.join(libs)
    if ld_debug:
        env.update(LD_DEBUG='libs', LD_DEBUG_OUTPUT='/run/glfix/ld/ld')
    for k, v in (extra or {}).items():
        C.need(k not in env or k in ('LD_LIBRARY_PATH',), f'--env may not override {k}')
        env[k] = v
    return env


def command(variant, mode, run, argv, chip='g17s-kernel', binds=(), libs=(), extra=None, mixed=False):
    """bwrap argv for one launch. run: host run directory (bound read-write at /run/glfix)."""
    C.need(variant in (*C.VARIANTS, 'system'), 'variant stock|cand|system')
    C.need(mode in ('probe', 'shim', 'gpu'), 'mode probe|shim|gpu')
    C.need(chip in CHIPS, f'chip one of {CHIPS}')
    C.need(variant != 'system' or mode == 'probe', 'the installed driver is only a routing control (probe mode)')
    C.need(not mixed or variant != 'system', '--mixed needs a private variant')
    run = Path(run)
    (run / 'ld').mkdir(parents=True, exist_ok=True)
    cmd = ['/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--new-session', '--cap-drop', 'ALL',
           '--ro-bind', '/usr', '/usr', '--symlink', 'usr/bin', '/bin', '--symlink', 'usr/lib', '/lib',
           '--symlink', 'usr/bin', '/sbin', '--proc', '/proc', '--dev', '/dev',
           '--size', C.TMP_SIZE, '--tmpfs', '/tmp',
           '--dir', '/tmp/home', '--perms', '0700', '--dir', '/tmp/xdg', '--bind', str(run), '/run/glfix']
    for f in ('/etc/ld.so.cache', '/etc/ld.so.conf'):
        if Path(f).exists():
            cmd += ['--ro-bind', f, f]
    if variant != 'system':
        vj = run / f'50_glfix_{variant}.json'
        vj.write_text(json.dumps(vendor_json(variant), indent=1) + '\n')
        cmd += ['--ro-bind', str(C.OUT / variant), sandbox_root(variant),
                '--ro-bind', str(vj), f'/etc/glfix/50_glfix_{variant}.json']
    if mode == 'gpu':
        cmd += ['--dev-bind', '/dev/dri/renderD128', '/dev/dri/renderD128', '--ro-bind', '/sys', '/sys']
        if Path('/run/udev').exists():
            cmd += ['--ro-bind', '/run/udev', '/run/udev']
    else:   # no device node at all; CPU topology only (Mesa sizes its thread pools from it)
        cmd += ['--ro-bind', '/sys/devices/system/cpu', '/sys/devices/system/cpu']
    for host, inside in binds:
        cmd += ['--ro-bind', str(host), str(inside)]
    cmd += ['--chdir', '/run/glfix', '--clearenv']
    for k, v in environment(variant, mode, chip, libs, extra, mixed).items():
        cmd += ['--setenv', k, v]
    return cmd + ['--', *map(str, argv)]


# ------------------------------------------------------------------------------------------------ GPU gate
class GpuLock:
    """The shared GPU lock of summit/graphics (flock, non-blocking). Opened read-only and never created here."""

    def __init__(self):
        self.fd = None

    def acquire(self):
        C.need(SHARED_LOCK.exists(), f'{SHARED_LOCK} does not exist; not creating it')
        self.fd = os.open(SHARED_LOCK, os.O_RDONLY | os.O_CLOEXEC)
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(self.fd)
            self.fd = None
            raise SystemExit('glfix: the shared GPU lock is held by someone else')

    def release(self):
        if self.fd is not None:
            fcntl.flock(self.fd, fcntl.LOCK_UN)
            os.close(self.fd)
            self.fd = None


def kernel_lines():
    out = sp.run(['/usr/bin/journalctl', '-b', '-k', '--no-pager', '-o', 'cat'], capture_output=True, text=True,
                 timeout=30, env={'PATH': '/usr/bin', 'LC_ALL': 'C'}).stdout
    return out.splitlines()


def gpu_gate():
    ok, why = C.gpu_slot_now()
    C.need(ok, 'GPU mode refused: ' + why)
    s = C.sense()
    C.need(s['ac'] == 1, 'GPU mode refused: not on AC')
    C.need(s['C'] is not None and s['C'] < C.GPU_START_MAX_C, f"GPU mode refused: die {s['C']} C, need < 60 C")
    return s


# ------------------------------------------------------------------------------------------------ launch
def launch(variant, mode, argv, run=None, chip='g17s-kernel', binds=(), libs=(), extra=None, mixed=False,
           timeout=120, check_routing=True, need_gl=True):
    """Verify the tree, run argv sandboxed under the guard, verify routing. Returns the record."""
    if mode != 'gpu':       # refuse up front, before anything is written
        ok, why = C.light_ok()
        C.need(ok, f'{mode} launch refused outside a light window or slot: {why}')
    else:
        ok, why = C.gpu_slot_now()
        C.need(ok, 'GPU mode refused: ' + why)
    C.contained('gpu' if mode == 'gpu' else 'shim')      # there is no 'gpu' session yet, so GPU mode refuses
    if variant != 'system':
        bad = inventory.verify(variant)
        C.need(not bad, f'out/{variant} does not match its inventory: {bad[:5]}')
    run = Path(run or C.EVIDENCE / 'runs' / f"launch-{variant}-{mode}-{time.strftime('%Y%m%d-%H%M%S')}")
    run.mkdir(parents=True, exist_ok=True)
    cmd = command(variant, mode, run, argv, chip, binds, libs, extra, mixed)
    C.dump(run / 'command.json', dict(variant=variant, mode=mode, chip=chip if mode == 'shim' else None,
                                      argv=list(map(str, argv)), bwrap=cmd, mixed=mixed,
                                      inventory=None if variant == 'system' else inventory.load(variant)['digest']))
    lock, k0, s0 = None, None, None
    if mode == 'gpu':
        s0 = gpu_gate()
        lock = GpuLock()
        lock.acquire()
        k0 = kernel_lines()
    try:
        rec = C.guarded(cmd, run / 'output.txt', run / 'sensors.jsonl', timeout, env={'PATH': '/usr/bin'},
                        nice=15, mode='gpu' if mode == 'gpu' else 'build',
                        blocked_fn=(lambda: (not C.gpu_slot_now()[0], C.gpu_slot_now()[1])) if mode == 'gpu'
                        else (lambda: (not C.light_ok()[0], C.light_ok()[1])))
    finally:
        if lock:
            k1 = kernel_lines()
            lock.release()
    if mode == 'gpu':
        rec['kernel_new'] = k1[len(k0):] if k1[:len(k0)] == k0 else ['kernel log rotated or changed: compare by hand']
        rec['start'] = s0
    rec.update(variant=variant, mode=mode, run=str(run))
    if rec['stop'] is not None:      # an incomplete process cannot establish what was tested
        C.dump(run / 'launch.json', rec)
        C.need(False, f"guard stop {rec['stop']} in {run}")
    if variant != 'system':
        bad = inventory.verify(variant)
        rec['inventory_after'] = 'verified' if not bad else bad
    if check_routing:
        expect = 'cand' if variant == 'system' else variant      # system: checked as if it claimed to be cand
        inv = inventory.load(expect) if inventory.path(expect).is_file() else {'files': {}}
        rec['routing'] = route.check_run(run, expect, inv, shim=mode == 'shim', need_gl=need_gl)
    C.dump(run / 'launch.json', rec)
    return rec


def main(argv):
    if '--' in argv:
        i = argv.index('--')
        argv, prog = argv[:i], argv[i + 1:]
    else:
        prog = []
    opt = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d
    multi = lambda k: [argv[i + 1] for i, a in enumerate(argv) if a == k]
    cmd = argv[0] if argv else ''
    os.umask(0o077)
    C.need(os.geteuid() == os.getuid() != 0, 'run as the unprivileged user')
    if cmd == 'env' and len(argv) >= 3:
        print(json.dumps(environment(argv[1], argv[2], opt('--chip', 'g17s-kernel')), indent=1))
    elif cmd == 'probe' and len(argv) >= 2:
        rec = launch(argv[1], 'probe', ['/usr/bin/python3', '-I', '-c', PROBE], run=opt('--run'),
                     mixed='--mixed' in argv, timeout=60)
        print(json.dumps({k: rec[k] for k in ('rc', 'stop', 'routing', 'run')}, indent=1))
        sys.exit(0 if rec['rc'] == 0 and rec['routing']['ok'] else 1)
    elif cmd == 'run' and len(argv) >= 3 and prog:
        binds = []
        for b in multi('--bind'):
            host, _, inside = b.partition(':')
            binds.append((host, inside or host))
        extra = dict(e.split('=', 1) for e in multi('--env'))
        rec = launch(argv[1], argv[2], prog, run=opt('--run'), chip=opt('--chip', 'g17s-kernel'), binds=binds,
                     libs=multi('--lib'), extra=extra, mixed='--mixed' in argv, timeout=int(opt('--timeout', 120)))
        print(json.dumps({k: rec.get(k) for k in ('rc', 'stop', 'wall_s', 'routing', 'run', 'kernel_new')}, indent=1))
        sys.exit(0 if rec['rc'] == 0 and rec['routing']['ok'] else 1)
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
