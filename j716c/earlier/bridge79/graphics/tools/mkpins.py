#!/usr/bin/python3 -IB
"""Write pins.json: the kernel, DRM uAPI and userspace identity that the 79 graphics qualification is pinned to.

    python3 -IB tools/mkpins.py [--check]      # --check: compare with the existing pins.json, write nothing

Inputs are read-only: /usr/lib/modules/<release>/ (both installed module trees), the installed Mesa, loader and
libdrm files, the account's graphics launchers, the saved uAPI headers in evidence/pins/uapi and the uAPI matrix
from tools/uapi_abi.py. No device is opened. Source facts that cannot be read from files (which feature bits the
kernel sets for G17C) were read in upstream source at the pinned commits and are recorded with their lines.
"""
from pathlib import Path
import hashlib, json, pwd, os, subprocess, sys

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(pwd.getpwuid(os.getuid()).pw_dir)
OUT = ROOT / 'pins.json'

BUILDS = {
    '58': {'release': '7.3.0-1-58-ARCH', 'linux': '84734bd09c79f298a478c7483a1ba611621d6964', 'branch': 'main',
           'uapi_header': 'asahi_drm.h@58-84734bd0', 'uapi_blob': '74c77b1e26076b227b103b9f38d78ae550a9102e',
           'config_source': 'alarm-aurora testing-20261210.1'},
    '79': {'release': '7.3.0-1-79-ARCH', 'linux': 'eaa4888ea110be7d054c0d8c04de44b90971fc0d', 'branch': 'rtb-1',
           'uapi_header': 'asahi_drm.h@79-eaa4888e', 'uapi_blob': '56165f64e2f3b6afc0a085926130609f50419409',
           'config_source': 'alarm-aurora testing-20261219.7 .. 20261220.2'},
}
CONFIG_KEYS = ('CONFIG_DRM_ASAHI', 'CONFIG_DRM_AURORA', 'CONFIG_ARM64_MEMORY_MODEL_CONTROL',
               'CONFIG_ARM64_ACTLR_STATE', 'CONFIG_ARM64_SME', 'CONFIG_ARM64_16K_PAGES', 'CONFIG_DRM_APPLE')
USERSPACE_FILES = ['/usr/lib/libvulkan_asahi.so', '/usr/lib/libgallium-26.3.0-devel.so',
                   '/usr/share/vulkan/icd.d/asahi_icd.aarch64.json', '/usr/lib/libvulkan.so.1',
                   '/usr/lib/libdrm.so.2', '/usr/lib/libEGL_mesa.so.0', '/usr/lib/libGLX_mesa.so.0',
                   '/usr/lib/libgbm.so.1', '/usr/share/glvnd/egl_vendor.d/50_mesa.json']
PACKAGES = ('mesa-aurora', 'vulkan-aurora', 'libdrm', 'vulkan-icd-loader', 'libglvnd', 'llvm-libs',
            'vulkan-mesa-implicit-layers', 'wayland', 'xorg-xwayland')
LAUNCHERS = {  # name: kernel gate found by reading the launcher (see README "Launchers on 79")
    'eyelinux-gfx': 'f20 and vulkan-f20 only on 7.3.0-1-58-ARCH (F20_KERNEL); zink, vulkan, system: no kernel check',
    'eyelinux-vulkan': 'refuses unless the release is 7.3.0-1-58-ARCH (stock())',
    'eyelinux-blender': 'no kernel check (OpenGL through Zink via blender_launch.prepare)',
    'eyelinux-godot': 'no kernel check',
    'eyelinux-zink': 'no kernel check',
    'eyelinux-x64': 'no kernel check',
    'eyelinux-x64-ordered': 'checks Apple hardware ordering before start',
    'eyelinux-x64-wayland': 'no kernel check',
    'eyelinux-x86': 'no kernel check',
}


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def modinfo(path, field):
    r = subprocess.run(['/usr/bin/modinfo', '-F', field, str(path)], capture_output=True, text=True, timeout=10)
    return [x for x in r.stdout.splitlines() if x]


def kernel(b):
    rel = BUILDS[b]['release']
    mod = Path('/usr/lib/modules') / rel / 'kernel/drivers/gpu/drm/asahi/aurora.ko'
    if not mod.exists():
        mod = next((Path('/usr/lib/modules') / rel).rglob('aurora.ko*'))
    parms = sorted({p.split(':', 1)[0] for p in modinfo(mod, 'parm')})
    alias = modinfo(mod, 'alias')
    cfg = {}
    for ln in (Path('/usr/lib/modules') / rel / 'config').read_text().splitlines():
        k = ln.split('=', 1)[0].replace('# ', '').split(' ')[0]
        if k.startswith(CONFIG_KEYS):
            cfg[k] = ln.split('=', 1)[1] if '=' in ln else 'n'
    aurora_ko = list((Path('/usr/lib/modules') / rel).rglob('drm_aurora.ko*'))
    live = {}
    if os.uname().release == rel and Path('/sys/module/aurora/parameters').is_dir():
        # Only parameters with a non-zero mode appear in sysfs (41 of 65 on 58); record the set seen while running.
        names = sorted(p.name for p in Path('/sys/module/aurora/parameters').iterdir())
        live = {'sysfs_parm_names_sha256': hashlib.sha256('\n'.join(names).encode()).hexdigest(),
                'sysfs_parm_count': len(names),
                'coresize': int(Path('/sys/module/aurora/coresize').read_text())}
    else:
        old = json.loads(OUT.read_text())['kernels'].get(b, {}) if OUT.exists() else {}
        live = {k: old[k] for k in ('sysfs_parm_names_sha256', 'sysfs_parm_count', 'coresize') if k in old}
    return dict(BUILDS[b], module=str(mod.relative_to('/usr/lib/modules')), module_sha256=sha(mod),
                vermagic=modinfo(mod, 'vermagic')[0], parm_count=len(parms),
                parm_names_sha256=hashlib.sha256('\n'.join(parms).encode()).hexdigest(), parm_names=parms,
                alias_agx_t6050=any('agx-t6050' in a for a in alias), drm_aurora_module=bool(aurora_ko),
                config=dict(sorted(cfg.items())), config_sha256=sha(Path('/usr/lib/modules') / rel / 'config'),
                uapi_header_sha256=sha(ROOT / 'evidence/pins/uapi' / BUILDS[b]['uapi_header']), **live)


def packages():
    res = {}
    for d in Path('/var/lib/pacman/local').iterdir():
        for p in PACKAGES:
            rest = d.name[len(p) + 1:]
            if d.name.startswith(p + '-') and rest[:1].isdigit() and rest.count('-') == 1:
                res[p] = rest
    return dict(sorted(res.items()))


def launcher(name):
    p = HOME / '.local/bin' / name
    if not p.exists():
        return None
    t = p.resolve()
    return {'link': p.is_symlink(), 'target': str(t).replace(str(HOME), '~'), 'sha256': sha(t),
            'kernel_gate': LAUNCHERS[name]}


def build():
    matrix = json.loads((ROOT / 'evidence/pins/uapi-matrix.json').read_text())
    installed = matrix['mesa_vs_kernel']['d1c183b2c39 (installed mesa/vulkan-aurora 26.3)']
    pins = {
        'schema': 1,
        'generated_by': 'tools/mkpins.py',
        'machine': 'J716c (MacBook Pro 16-inch, M5 Max, t6050), GPU compatible apple,agx-g17c',
        'kernels': {b: kernel(b) for b in BUILDS},
        'render_driver': 'aurora',     # drm/asahi module name on 58 and 79; drm_aurora (80+) is not qualified here
        'userspace': {'packages': packages(), 'files': {f: sha(f) for f in USERSPACE_FILES},
                      'mesa_commit': 'd1c183b2c39e8be2a5ffd3b99c350c241b793725',
                      'mesa_uapi_header_sha256': sha(ROOT / 'evidence/pins/uapi/mesa-asahi_drm.h@d1c183b2c39')},
        'uapi': {
            'kernel_58_to_79': matrix['kernel_58_to_79']['verdict'],
            'kernel_58_to_79_additions': matrix['kernel_58_to_79']['kernel_adds'],
            'installed_mesa_vs_58': installed['58']['verdict'],
            'installed_mesa_vs_79': installed['79']['verdict'],
            'matrix_sha256': sha(ROOT / 'evidence/pins/uapi-matrix.json'),
            'g17_get_params': {
                'source_58': 'drivers/gpu/drm/asahi/g17/mod.rs:3217-3260 @84734bd0',
                'source_79': 'drivers/gpu/drm/asahi/g17/mod.rs:3470-3520 @eaa4888e',
                'added_bits_79': {'4': 'RENDER_TIMESTAMP_COPIES', '5': 'COMPUTE_TIMESTAMP_COPIES'},
                'added_bits_79_other_variants': {'27': 'WHOLE_ATTACHMENT_RENDERS (non-M5 command sets only)',
                                                 '57': 'RAY_QUERY_RESOURCES (G17P register boards only)'},
                'helpers_unchanged': ['ordered_partial_renders_feature', 'compute_channel_features',
                                      'idle_vm_reclaim_feature', 'compute_channels_per_owner',
                                      'file.rs get_params common part'],
                'installed_mesa_reads_bits_4_5': False,
                'private_mesa_reads_bits_4_5': ['53d0ae50e04 hk_frame_anatomy.c:389-391',
                                                '6ef90e98042 hk_frame_anatomy.c:389-391, hk_queue.c:7708-7712'],
                'expected_feature_delta_79_minus_58': (1 << 4) | (1 << 5),
            },
        },
        'tso': {'prctl': {'PR_GET_MEM_MODEL': 0x6d4d444c, 'PR_SET_MEM_MODEL': 0x4d4d444c, 'TSO': 1},
                'source': 'arch/arm64/kernel/process.c arch_prctl_mem_model_set identical at both pins; '
                          'CONFIG_ARM64_MEMORY_MODEL_CONTROL=y and CONFIG_ARM64_ACTLR_STATE=y in both configs'},
        'launchers': {n: launcher(n) for n in LAUNCHERS},
        'not_qualified_here': ['builds 80-84 (drm_aurora, Mesa 27 aurora-agx pairing)',
                               'private drivers on 79 (d14 53d0ae5, d20/f20 6ef90e9): kernel-gated to 58 by their launchers'],
    }
    return pins


def main(argv):
    pins = build()
    text = json.dumps(pins, indent=1, sort_keys=True) + '\n'
    if '--check' in argv:
        old = OUT.read_text() if OUT.exists() else ''
        print('pins.json up to date' if old == text else 'pins.json differs from the current system')
        return 0 if old == text else 1
    OUT.write_text(text)
    print('wrote', OUT.relative_to(ROOT), hashlib.sha256(text.encode()).hexdigest())
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
