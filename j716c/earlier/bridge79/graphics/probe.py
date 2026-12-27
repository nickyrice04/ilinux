#!/usr/bin/python3 -IB
"""Graphics qualification snapshot for build 58 (reference) and build 79 (guarded trial) on the J716c.

    python3 -IB summit/bridge79/graphics/probe.py [--pins FILE] [--pretty]

Prints one JSON document. Exit 0 pass, 1 regression, 2 unavailable (not this machine's GPU, a kernel that is not
pinned, or the pins are missing). Writes nothing and opens no device: it reads sysfs attributes and symbolic links,
the installed module trees and libraries, the account's launcher files and this folder's evidence, and asks the
kernel for this process's own memory model (prctl GET). It prints no serial numbers, device or client IDs,
host name, user name, home path or file contents. Runs in about a second.

What "pass" means: the running kernel, its GPU module, the uAPI pairing and the installed graphics userspace are
exactly the pinned ones, the GPU is bound to the pinned driver, and x86 hardware ordering is available. It is a
static check. Whether this build renders correctly on this GPU is shown under "runtime" from the evidence of
supervised GPU runs (qual.py); without such evidence the build is labelled untested hardware.
"""
from pathlib import Path
import ctypes, hashlib, json, os, pwd, sys, time

T0 = time.monotonic()
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'tools'))
try:
    import b79evidence as evidence_gate
finally:
    sys.path.pop(0)
HOME = Path(pwd.getpwuid(os.getuid()).pw_dir)
SYS = Path('/sys')
PR_GET_MEM_MODEL = 0x6d4d444c
AT_HWCAP2, HWCAP2_SME = 26, 1 << 23


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def read(p):
    try:
        return Path(p).read_text().strip()
    except OSError:
        return None


def tilde(p):
    s = str(p)
    return '~' + s[len(str(HOME)):] if s.startswith(str(HOME) + '/') else s


class Probe:
    def __init__(self, pins, sysroot=SYS, release=None, home=HOME, evidence=HERE / 'evidence/runs'):
        self.pins, self.sys, self.home, self.evidence = pins, Path(sysroot), Path(home), Path(evidence)
        self.release = release or os.uname().release
        self.checks, self.notes = [], []

    def check(self, cid, ok, detail, severity='regression'):
        """severity: regression (fails the snapshot), unavailable, or warn (reported only)."""
        self.checks.append({'id': cid, 'ok': bool(ok), 'severity': severity, 'detail': detail})
        return ok

    # ------------------------------------------------------------------ GPU and kernel
    def gpu(self):
        drm = self.sys / 'class/drm'
        nodes = sorted(p.name for p in drm.glob('renderD*')) if drm.is_dir() else []
        info = {'render_nodes': len(nodes), 'render_driver': None, 'compatible': None}
        if nodes:
            dev = drm / nodes[0] / 'device'
            drv = dev / 'driver'
            info['render_driver'] = os.path.basename(os.readlink(drv)) if drv.is_symlink() else None
            comp = dev / 'of_node/compatible'
            try:
                info['compatible'] = [c for c in comp.read_bytes().decode('ascii', 'replace').split('\0') if c]
            except OSError:
                pass
        info['drm_aurora_loaded'] = (self.sys / 'module/drm_aurora').is_dir()
        info['aurora_loaded'] = (self.sys / 'module/aurora').is_dir()
        return info

    def kernel(self, build):
        k = self.pins['kernels'][build]
        mods = Path('/usr/lib/modules') / self.release
        mod = Path('/usr/lib/modules') / k['module']
        ok_mod = mod.is_file() and sha(mod) == k['module_sha256']
        self.check('kernel.module_file', ok_mod, f'{k["module"]} matches the pinned build' if ok_mod
                   else 'installed GPU module differs from the pinned build')
        # The loaded module must be the pinned file: every parameter it exports must be named in that file, and
        # where the running build was observed (58 now, 79 after its first supervised run) the exported set and
        # the core size must match exactly. Parameters with mode 0 are not exported (41 of 65 on 58).
        pdir = self.sys / 'module/aurora/parameters'
        names = sorted(p.name for p in pdir.iterdir()) if pdir.is_dir() else []
        # Byte search, not modinfo: 31 of the 41 parameters exported on 58 are Rust-side and have no modinfo entry.
        # Build 79 drops 20 of them (19 g17p_* diagnostics and gem_stats), so a 58 module under the 79 name fails here.
        blob = mod.read_bytes() if mod.is_file() else b''
        missing = [n for n in names if b'\0' + n.encode() + b'\0' not in blob and b'\0' + n.encode() not in blob]
        self.check('kernel.loaded_module_parameters', names and not missing,
                   f'{len(names)} exported parameters, all named in the pinned module file' if names and not missing
                   else f'{len(missing)} exported parameters unknown to the pinned module file')
        if 'sysfs_parm_names_sha256' in k:
            h = hashlib.sha256('\n'.join(names).encode()).hexdigest()
            core = read(self.sys / 'module/aurora/coresize')
            self.check('kernel.loaded_module_identity', h == k['sysfs_parm_names_sha256'] and
                       core == str(k['coresize']), 'exported parameter set and core size as observed on '
                       f'build {build}' if h == k['sysfs_parm_names_sha256'] and core == str(k['coresize'])
                       else f'loaded module differs from the one observed on build {build}')
        else:
            self.notes.append(f'build {build}: loaded-module size and exported parameters are recorded on its first '
                              'supervised run (tools/mkpins.py while running it)')
        cfg = mods / 'config'
        self.check('kernel.config', cfg.is_file() and sha(cfg) == k['config_sha256'],
                   'module tree config matches the pinned package config')
        return {'release': self.release, 'build': build, 'linux': k['linux'][:12], 'branch': k['branch'],
                'module_parameters': len(names)}

    # ------------------------------------------------------------------ userspace
    def userspace(self):
        want = self.pins['userspace']['files']
        changed = []
        for f, h in want.items():
            try:
                if sha(f) != h:
                    changed.append(f)
            except OSError:
                changed.append(f + ' (missing)')
        self.check('userspace.files', not changed, 'installed Mesa, loader, libdrm and ICD match the pins'
                   if not changed else 'changed since qualification: ' + ', '.join(changed))
        pk = self.pins['userspace']['packages']
        have = {}
        local = Path('/var/lib/pacman/local')
        names = [d.name for d in local.iterdir()] if local.is_dir() else []
        for p in pk:
            for n in names:
                rest = n[len(p) + 1:]
                if n.startswith(p + '-') and rest[:1].isdigit() and rest.count('-') == 1:
                    have[p] = rest
        diff = {p: [v, have.get(p)] for p, v in pk.items() if have.get(p) != v}
        self.check('userspace.packages', not diff, 'package versions as pinned' if not diff else f'differs: {diff}')
        return {'mesa': pk.get('mesa-aurora'), 'vulkan': pk.get('vulkan-aurora'),
                'mesa_commit': self.pins['userspace']['mesa_commit'][:11], 'files_checked': len(want),
                'packages': {p: have.get(p) for p in pk}}

    def uapi(self, build):
        u = self.pins['uapi']
        verdict = u['installed_mesa_vs_' + build]
        m = HERE / 'evidence/pins/uapi-matrix.json'
        intact = m.is_file() and sha(m) == u['matrix_sha256']
        self.check('uapi.pairing', verdict in ('identical', 'compatible'),
                   f'installed Mesa d1c183b vs drm/asahi uAPI of build {build}: {verdict}')
        self.check('uapi.evidence', intact, 'saved uAPI matrix unchanged', severity='warn')
        g = u['g17_get_params']
        return {'installed_mesa': verdict, 'kernel_58_to_79': u['kernel_58_to_79'],
                'g17c_feature_bits_added_by_79': sorted(g['added_bits_79'].values()) if build == '79' else [],
                'installed_mesa_uses_added_bits': g['installed_mesa_reads_bits_4_5']}

    # ------------------------------------------------------------------ x86 ordering and CPU features
    def cpu(self, build):
        libc = ctypes.CDLL(None, use_errno=True)
        libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
        r = libc.prctl(PR_GET_MEM_MODEL, 0, 0, 0, 0)
        tso = r >= 0
        self.check('x86.hardware_tso', tso, 'PR_GET_MEM_MODEL answers; Box64/FEX can request x86 ordering'
                   if tso else 'memory-model prctl unavailable: translated x86 programs lose hardware ordering')
        libc.getauxval.restype = ctypes.c_ulong
        libc.getauxval.argtypes = [ctypes.c_ulong]
        sme = bool(libc.getauxval(AT_HWCAP2) & HWCAP2_SME)
        expect = build == '58'          # 71-79 hide SME by default (arm64.nosme, upstream #6008/#6809)
        self.check('cpu.sme_visibility', sme == expect, f'SME {"visible" if sme else "hidden"} '
                   f'(expected {"visible" if expect else "hidden"} on {build}); affects CPU (llvmpipe/lavapipe) '
                   'fallback code generation only', severity='warn')
        return {'hardware_tso': tso, 'sme_visible': sme}

    # ------------------------------------------------------------------ launchers
    def launchers(self, build):
        res = {}
        for name, pin in self.pins['launchers'].items():
            p = self.home / '.local/bin' / name
            if pin is None:
                res[name] = 'absent (absent when pinned)' if not p.exists() else 'present (absent when pinned)'
                continue
            try:
                same = sha(p.resolve()) == pin['sha256']
            except OSError:
                same = None
            res[name] = {'pinned': same, 'on_this_build': gate(name, build)}
            if same is not True:
                self.check('launcher.' + name, False, 'launcher missing or changed since pinning', severity='warn')
        sel = self.home / '.config/eyelinux/gfx-select.json'
        try:
            data = json.loads(sel.read_text())
            res['gfx_choices'] = {a: (v.get('path') if isinstance(v, dict) else None) for a, v in
                                  data.get('apps', {}).items() if a in ('blender', 'godot')}
        except (OSError, ValueError, AttributeError):
            res['gfx_choices'] = None
        return res

    # ------------------------------------------------------------------ runtime evidence
    def runtime(self, build, fingerprint):
        best = None
        if self.evidence.is_dir():
            for v in self.evidence.glob('*/verdict.json'):
                d = evidence_gate.read_json(v)
                if not isinstance(d, dict) or type(d.get('finished')) is not str:
                    continue
                # Only system-driver qualification runs count (subset smoke or full on the GPU). A private-driver
                # case (s2-d14), a CPU dry run, or a run that ended incomplete (not ready, thermal, battery, slot
                # end) does not qualify the build. A later resource stop must override a previous pass.
                if d.get('subset') not in ('smoke', 'full') or not (
                        d.get('verdict') in ('pass', 'regression') or
                        d.get('verdict') == 'safety-stop' and d.get('safety_kind') in
                        ('kernel', 'timeout', 'resources', 'memory', 'killed', 'mem-scope', 'tasks-scope', 'mem-low')):
                    continue
                if d.get('release') == self.release and d.get('userspace') == fingerprint and d.get('gpu') is True:
                    if d.get('verdict') == 'pass' and (d.get('build') != build or
                            not evidence_gate.complete(d, v.parent.name)):
                        continue
                    if best is None or d.get('finished', '') > best.get('finished', ''):
                        best = dict(d, run=v.parent.name)
        if best is None and build == '58':
            return {'status': 'reference', 'label': 'build 58: GPU results of summit/graphics (README.md, '
                    'GRAPHICS-EXT.md) on this userspace. No complete run with the current limits.'}
        if best is None:
            return {'status': 'untested', 'label': f'build {build}: GPU rendering not yet qualified on this J716c '
                    '(untested hardware; static pins only)'}
        ok = best.get('verdict') == 'pass'
        self.check('runtime.latest_gpu_run', ok, f'{best["run"]}: {best.get("verdict")} '
                   f'({best.get("subset")}, {best.get("passed")}/{best.get("steps")} steps)')
        return {'status': 'qualified' if ok else 'failed', 'run': best['run'], 'subset': best.get('subset'),
                'finished': best.get('finished')}


def gate(name, build):
    """What each installed launcher does on this build (read from the launchers, see README)."""
    if build == '58':
        return 'as qualified on 58'
    return {'eyelinux-vulkan': 'refuses (58 only); applications start normally on the system driver',
            'eyelinux-gfx': 'zink/vulkan/system run unchanged on 79 (no kernel check); f20 falls back to the '
                            'system driver',
            'eyelinux-x64-ordered': 'runs only if hardware ordering is confirmed'}.get(name, 'no kernel check')


def fingerprint(pins):
    return hashlib.sha256(json.dumps(pins['userspace']['files'], sort_keys=True).encode()).hexdigest()[:16]


def run(pins, **kw):
    p = Probe(pins, **kw)
    out = {'schema': 1, 'tool': 'bridge79/graphics/probe.py'}
    gpu = p.gpu()
    out['gpu'] = {'compatible': next((c for c in (gpu['compatible'] or []) if 'agx' in c), None),
                  'render_nodes': gpu['render_nodes'], 'render_driver': gpu['render_driver'],
                  'drm_aurora_loaded': gpu['drm_aurora_loaded']}
    build = next((b for b, k in pins['kernels'].items() if k['release'] == p.release), None)
    out['build'] = build
    out['kernel_release'] = p.release
    if not gpu['render_nodes'] or not any('apple,agx' in c for c in gpu['compatible'] or []):
        p.check('gpu.present', False, 'no Apple AGX render node visible', severity='unavailable')
    elif build is None:
        p.check('kernel.pinned', False, f'kernel {p.release} is not one of the pinned builds (58, 79); builds 80+ '
                'switch to drm_aurora and are not qualified here', severity='unavailable')
    else:
        p.check('gpu.driver', gpu['render_driver'] == pins['render_driver'] and not gpu['drm_aurora_loaded'],
                f'render node bound to {gpu["render_driver"]}, drm_aurora '
                f'{"loaded" if gpu["drm_aurora_loaded"] else "not loaded"}')
        out['kernel'] = p.kernel(build)
        out['userspace'] = p.userspace()
        out['uapi'] = p.uapi(build)
        out['cpu'] = p.cpu(build)
        out['launchers'] = p.launchers(build)
        out['userspace_fingerprint'] = fingerprint(pins)
        out['runtime'] = p.runtime(build, out['userspace_fingerprint'])
        out['hardware_tested'] = out['runtime']['status'] in ('qualified', 'reference')
        if p.notes:
            out['notes'] = p.notes
        if build == '58':
            out['reference'] = ('build 58 GPU results: summit/graphics README.md and GRAPHICS-EXT.md '
                                '(Vulkan, Zink, native GL, Godot, Blender, x86 TSO)')
    out['checks'] = p.checks
    if any(not c['ok'] and c['severity'] == 'unavailable' for c in p.checks):
        out['verdict'], code = 'unavailable', 2
    elif any(not c['ok'] and c['severity'] == 'regression' for c in p.checks):
        out['verdict'], code = 'regression', 1
    else:
        out['verdict'], code = 'pass', 0
    out['failed'] = [c['id'] for c in p.checks if not c['ok'] and c['severity'] != 'warn']
    out['warnings'] = [c['id'] for c in p.checks if not c['ok'] and c['severity'] == 'warn']
    out['exit'] = code
    out['elapsed_s'] = round(time.monotonic() - T0, 3)
    return out, code


def main(argv):
    pins_path = Path(argv[argv.index('--pins') + 1]) if '--pins' in argv else HERE / 'pins.json'
    try:
        pins = json.loads(pins_path.read_text())
    except (OSError, ValueError) as e:
        print(json.dumps({'schema': 1, 'verdict': 'unavailable', 'exit': 2, 'error': f'pins: {type(e).__name__}'}))
        return 2
    try:
        out, code = run(pins)
    except Exception as e:      # a snapshot must answer; an internal error is "unavailable", never a pass
        out, code = {'schema': 1, 'verdict': 'unavailable', 'exit': 2,
                     'error': f'{type(e).__name__}: {str(e)[:200]}'.replace(str(HOME), '~')}, 2
    print(json.dumps(out, indent=1 if '--pretty' in argv else None, sort_keys=True))
    return code


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
