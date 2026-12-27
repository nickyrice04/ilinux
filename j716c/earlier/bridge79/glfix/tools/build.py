#!/usr/bin/python3 -IB
"""Sandboxed two-stage build of the native GL stack of Mesa d1c183b2c39: a stock control and the candidate
with summit/graphics/native-fixes patches 0001 and 0002, built identically.

  build.py plan                       budget, options and commands; runs nothing
  build.py env                        verify tools and exported sources inside a light or build session
  build.py preflight                  env, then configure stage A on one core and probe the stage B
                                      dependencies inside the sandbox (allowed in a light window)
  build.py tools   [--jobs N]         stage A: mesa_clc, vtn_bindgen2, asahi_clc from the stock tree, with LLVM
  build.py stock   [--jobs N]         stage B, stock tree:     configure, build, install, collect to out/stock
  build.py cand    [--jobs N]         stage B, candidate tree: configure, build, install, collect to out/cand
  build.py all     [--jobs N]         tools, stock, cand
  build.py clean                      disabled, scratch is private and expires with the session

Both stage B builds see the same paths inside the sandbox (/build/src, /build/out, /build/tools), the same
options, flags, compiler, tools and environment; only the bound host directories differ. Their outputs may
therefore differ only where the patched files are compiled in (libgallium), which inventory.py checks.

Isolation (adapted from summit/graphics/src/build/mesafix.py, read only, not imported): bwrap with every
namespace unshared (no network), no device nodes but the bwrap minimal /dev, a tmpfs /tmp and HOME, /usr
overlaid read-only with the pinned toolchain staged by summit/graphics/src/build/stage.py, read-only sources,
cleared environment. Guard (tools/common.py): nice 15, idle I/O, N jobs; the whole process tree is stopped off AC,
below 8 GiB MemAvailable, outside a granted slot in windows.json, at the step timeout or the slot end. From 80 C it
may pause until 70 C for at most 120 s per step. Builds run only inside a containment/contain.py session.
"""
import hashlib
import json
import os
import shutil
import subprocess as sp
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

B = C.BUILDENV
STAGE_DEPS = ['llvm', 'libclc', 'spirv-llvm-translator', 'spirv-headers', 'python-mako', 'python-markupsafe',
              'python-ply']
WLP = C.GRAPHICS / 'bin/sys/wayland-protocols-1.50-1-any'
MAKEPKG_C = ('-march=armv8-a -mno-omit-leaf-frame-pointer -O2 -pipe -fstack-protector-strong -fno-plt -fexceptions '
             '-Wp,-D_FORTIFY_SOURCE=3 -Wformat -Werror=format-security -fstack-clash-protection -fno-omit-frame-pointer')
MAKEPKG_LD = '-Wl,-O1 -Wl,--sort-common -Wl,--as-needed -Wl,-z,relro -Wl,-z,now -Wl,-z,pack-relative-relocs'
VERSION_SHA = C.VERSION_SHA         # GL_VERSION "... Mesa 26.3.0-devel (git-d1c183b2c3+glfix)", both variants
EPOCH = '1796180193'                 # committer time of d1c183b2c39 (SOURCE_DATE_EPOCH), checked in check_sources
BASE = ['--prefix=/usr', '--libexecdir=lib', '--buildtype=plain', '--wrap-mode=nodownload', '-Db_ndebug=true',
        '-Db_pie=true', '-Dgallium-drivers=asahi', '-Dvulkan-drivers=', '-Dplatforms=x11,wayland',
        '-Degl=enabled', '-Dglx=dri', '-Dgbm=enabled', '-Dglvnd=enabled', '-Dopengl=true', '-Dgles1=disabled',
        '-Dgles2=enabled', '-Dvalgrind=disabled', '-Dlibunwind=disabled', '-Dlmsensors=disabled',
        '-Dzstd=enabled', '-Dexpat=enabled', '-Dxmlconfig=enabled', '-Dvideo-codecs=', '-Dgallium-va=disabled',
        '-Dgallium-rusticl=false', '-Dmicrosoft-clc=disabled', '-Dvulkan-layers=', '-Dbuild-tests=false',
        '-Dinstall-mesa-clc=false', '-Dinstall-precomp-compiler=false', '-Dtools=drm-shim']
TOOLS = ['src/compiler/clc/mesa_clc', 'src/compiler/spirv/vtn_bindgen2', 'src/asahi/clc/asahi_clc']
STAGE_A = ['-Dllvm=enabled', '-Dmesa-clc=enabled', '-Dprecomp-compiler=enabled']
STAGE_B = ['--native-file', '/build/tools.ini', '-Dllvm=disabled', '-Dspirv-tools=disabled', '-Dmesa-clc=system',
           '-Dprecomp-compiler=system']
SHIM = 'usr/lib/libasahi_noop_drm_shim.so'   # installed by d1c (src/asahi/drm-shim/meson.build, install : true)
TIMEOUT = {'tools': 3600, 'config': 900, 'build': 5400, 'install': 600}
INI = '[binaries]\n' + ''.join(f"{Path(t).name} = '/build/tools/{t}'\n" for t in TOOLS)
# Files collected from the DESTDIR install into out/<variant>; everything else (headers, pkgconfig) is left.
KEEP_PREFIXES = ('usr/lib/libEGL_mesa.so', 'usr/lib/libGLX_mesa.so', 'usr/lib/libgallium-', 'usr/lib/libgbm.so',
                 'usr/lib/gbm/', 'usr/lib/dri/', 'usr/share/drirc.d/', 'usr/share/glvnd/egl_vendor.d/', SHIM)


def tree_sha(root):
    out = {}
    for dp, dn, fn in os.walk(root):
        dn.sort()
        for n in sorted(fn):
            p = Path(dp) / n
            out[str(p.relative_to(root))] = ('link:' + os.readlink(p)) if p.is_symlink() else C.sha(p)
    return hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()


def check_env():
    """The staged toolchain must still be what summit/graphics/src/build/stage.py recorded."""
    prov = json.loads((B / 'provenance.json').read_text())
    C.need(tree_sha(B / 'toolchain') == prov['toolchain']['tree'], 'staged toolchain changed')
    for k in STAGE_DEPS:
        C.need(tree_sha(B / 'deps' / k) == prov['deps'][k]['tree'], 'staged dependency changed: ' + k)
    C.need(tree_sha(B / 'meson') == prov['meson']['tree'], 'staged meson changed')
    C.need(C.sha(B / 'tools/bin/ninja') == prov['ninja']['sha'], 'staged ninja changed')
    C.need(C.sha(WLP / 'verified.json') == prov['wayland_protocols']['verified_json'], 'wayland-protocols changed')
    gcc = sp.run(['gcc', '--version'], capture_output=True, text=True).stdout.splitlines()[0]
    C.need('16.1.1 20260430' in gcc, 'system GCC is not the release compiler 16.1.1 20260430: ' + gcc)
    return dict(provenance_json=C.sha(B / 'provenance.json'), toolchain=prov['toolchain']['tree'],
                deps={k: prov['deps'][k]['tree'] for k in STAGE_DEPS}, meson=prov['meson']['tree'],
                ninja=prov['ninja']['sha'], gcc=gcc)


def check_sources():
    rec = json.loads((C.EVIDENCE / 'src-export.json').read_text())
    for v in C.VARIANTS:
        C.need((C.WORK / f'src-{v}').is_dir(), f'{C.WORK}/src-{v} missing (tmpfs lost?): run tools/src.py export first')
    C.need(C.mesa_git('log', '-1', '--format=%ct', C.MESA_COMMIT).strip() == EPOCH, 'EPOCH is not the commit time')
    C.need(rec['commit'] == C.MESA_COMMIT and rec['tree'] == C.MESA_TREE, 'export record is for another commit')
    import src as S
    for path, (copy, want) in S.PATCHED.items():
        C.need(C.sha(C.WORK / 'src-cand' / path) == want, f'candidate {path} changed')
        blob = C.mesa_git('rev-parse', f'{C.MESA_COMMIT}:{path}').strip()
        C.need(C.git_blob_id(C.WORK / 'src-stock' / path) == blob, f'stock {path} is not the d1c blob')
    return rec


def sandbox(src, out, tools, sub, inst, argv):
    cmd = ['/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--new-session', '--cap-drop', 'ALL']
    layers = [Path('/usr'), B / 'toolchain/usr'] + [B / 'deps' / k / 'usr' for k in STAGE_DEPS] + [WLP / 'usr']
    for path in layers:
        cmd += ['--overlay-src', str(path)]
    cmd += ['--ro-overlay', '/usr', '--symlink', 'usr/bin', '/bin', '--symlink', 'usr/lib', '/lib',
            '--proc', '/proc', '--dev', '/dev', '--size', C.TMP_SIZE, '--tmpfs', '/tmp', '--dir', '/tmp/builduser',
            '--ro-bind', '/etc/os-release', '/etc/os-release',
            '--ro-bind', str(src), '/build/src', '--bind', str(sub), '/build/src/subprojects',
            '--bind', str(out), '/build/out', '--ro-bind', str(C.WORK / 'tools.ini'), '/build/tools.ini',
            '--ro-bind', str(B / 'meson/usr'), '/opt/meson', '--ro-bind', str(B / 'tools'), '/opt/tools']
    if tools is not None:
        cmd += ['--ro-bind', str(tools), '/build/tools']
    if inst is not None:
        cmd += ['--bind', str(inst), '/build/inst']
    cmd += ['--chdir', '/build', '--clearenv']
    env = dict(PATH='/opt/tools/bin:/opt/meson/bin:/usr/bin', HOME='/tmp/builduser', LC_ALL='C.UTF-8',
               LANG='C.UTF-8', TMPDIR='/tmp', SHELL='/bin/bash', TZ='UTC', PYTHONNOUSERSITE='1',
               PYTHONDONTWRITEBYTECODE='1', PYTHONPATH='/opt/meson/lib/python3/dist-packages',
               SOURCE_DATE_EPOCH=EPOCH, CC='gcc', CXX='g++', CFLAGS=MAKEPKG_C,
               CXXFLAGS=MAKEPKG_C + ' -Wp,-D_GLIBCXX_ASSERTIONS', LDFLAGS=MAKEPKG_LD,
               MESA_GIT_SHA1_OVERRIDE=VERSION_SHA, MESA_SHADER_CACHE_DISABLE='true')
    for k, v in env.items():
        cmd += ['--setenv', k, v]
    return ['/usr/bin/ionice', '-c', '3'] + cmd + ['--'] + argv


def step(run, label, argv, timeout, light=False):
    print(label, flush=True)
    C.dump(run / f'{label}.argv.json', argv)
    gate = (lambda: (not C.light_ok()[0], C.light_ok()[1])) if light else C.blocked_now
    end = C.slot_end()
    rec = C.guarded(argv, run / f'{label}.log', run / f'{label}-sensors.jsonl', timeout,
                    deadline=(end.timestamp() if end else None), blocked_fn=gate, nice=19 if light else 15)
    rec['label'] = label
    print(f"  {label}: rc={rec['rc']} wall={rec['wall_s']}s paused={rec['paused_s']}s C_max={rec['C_max']} "
          f"J={rec['J']} stop={rec['stop']}", flush=True)
    C.need(rec['rc'] == 0 and not rec['stop'], f'{label} failed, see {run}/{label}.log')
    return rec


def subprojects_copy(variant):
    sub = C.WORK / f'sub-{variant}'
    if not sub.exists():
        shutil.copytree(C.WORK / 'src-stock/subprojects', sub, symlinks=True)
        for dp, dn, fn in os.walk(sub):
            os.chmod(dp, 0o700)
            for n in fn:
                p = Path(dp) / n
                if not p.is_symlink():
                    os.chmod(p, 0o600 | (os.stat(p).st_mode & 0o100))
    return sub


def stage_tools(run, jobs):
    out = C.WORK / 'b-tools'
    out.mkdir(exist_ok=True)
    sub = subprojects_copy('tools')
    src = C.WORK / 'src-stock'
    again = ['--reconfigure'] if (out / 'meson-private/coredata.dat').is_file() else []
    steps = [step(run, 'tools-config', sandbox(src, out, None, sub, None,
                  ['meson', 'setup', *again, *BASE, *STAGE_A, 'out', 'src']), TIMEOUT['config'])]
    steps.append(step(run, 'tools-build', sandbox(src, out, None, sub, None,
                      ['ninja', '-C', 'out', '-j', str(jobs), *TOOLS]), TIMEOUT['tools']))
    C.need(all((out / t).is_file() for t in TOOLS), 'tools missing after the build')
    return steps


def stage_driver(run, variant, jobs):
    C.need(variant in C.VARIANTS, 'variant')
    tools = C.WORK / 'b-tools'
    C.need(all((tools / t).is_file() for t in TOOLS), 'build the tools first')
    src = C.WORK / f'src-{variant}'
    out, inst = C.WORK / f'b-{variant}', C.WORK / f'inst-{variant}'
    out.mkdir(exist_ok=True)
    if inst.exists():
        shutil.rmtree(inst)
    inst.mkdir()
    sub = subprojects_copy(variant)
    again = ['--reconfigure'] if (out / 'meson-private/coredata.dat').is_file() else []
    sb = lambda argv: sandbox(src, out, tools, sub, inst, argv)
    steps = [step(run, f'{variant}-config', sb(['meson', 'setup', *again, *BASE, *STAGE_B, 'out', 'src']),
                  TIMEOUT['config'])]
    steps.append(step(run, f'{variant}-build', sb(['ninja', '-C', 'out', '-j', str(jobs)]), TIMEOUT['build']))
    steps.append(step(run, f'{variant}-install', sb(['meson', 'install', '-C', 'out', '--no-rebuild',
                                                      '--destdir', '/build/inst', '--quiet']), TIMEOUT['install']))
    return steps, collect(variant, inst, out)


def collect(variant, inst, out):
    """Copy the runtime files into out/<variant> (read-only afterwards) and write its inventory."""
    import inventory
    dest = C.OUT / variant
    if dest.exists():
        for dp, dn, fn in os.walk(dest):
            os.chmod(dp, 0o700)
        shutil.rmtree(dest)
    n = 0
    for dp, dn, fn in os.walk(inst):
        for name in fn:
            p = Path(dp) / name
            rel = str(p.relative_to(inst))
            if rel.startswith(KEEP_PREFIXES):
                d = dest / rel
                d.parent.mkdir(parents=True, exist_ok=True)
                if p.is_symlink():
                    os.symlink(os.readlink(p), d)
                else:
                    shutil.copy2(p, d)
                n += 1
    C.need(n > 0, 'nothing installed')
    C.need((dest / SHIM).is_file(), 'drm-shim library missing from the install')
    inv = inventory.write(variant)
    # Every library of this install that a collected object needs must have been collected too; otherwise its
    # soname would resolve to the installed copy at run time.
    built = {Path(dp, f).name for dp, dn, fn in os.walk(inst) for f in fn if '.so' in f}
    kept = {Path(r).name for r in inv['files']}
    for rel, rec in inv['files'].items():
        for need in (rec.get('elf') or {}).get('needed', []):
            C.need(need not in built or need in kept, f'{rel} needs {need}, built but not collected')
    for dp, dn, fn in os.walk(dest, topdown=False):
        for name in fn:
            p = Path(dp) / name
            if not p.is_symlink():
                os.chmod(p, 0o500 if os.stat(p).st_mode & 0o100 else 0o400)
        os.chmod(dp, 0o500)
    return dict(files=n, inventory=inv['digest'])


# pkg-config modules the stage B GL build needs beyond what the graphics Vulkan build already proved
GL_DEPS = ['libglvnd', 'egl', 'gl', 'x11', 'x11-xcb', 'xcb', 'xcb-dri2', 'xcb-dri3', 'xcb-present', 'xcb-sync',
           'xcb-xfixes', 'xcb-randr', 'xcb-glx', 'xcb-shm', 'xext', 'xfixes', 'xxf86vm', 'xshmfence', 'xrandr',
           'libdrm', 'expat', 'libzstd', 'zlib', 'wayland-client', 'wayland-server', 'wayland-egl-backend',
           'wayland-protocols', 'wayland-scanner']


def probe_deps(run):
    """pkg-config versions of the GL dependencies, as seen inside the build sandbox (one process)."""
    src = C.WORK / 'src-stock'
    sub = subprojects_copy('tools')
    argv = sandbox(src, C.WORK / 'b-tools', None, sub, None,
                   ['sh', '-c', 'for m in "$@"; do printf "%s " "$m"; pkg-config --modversion "$m" 2>&1 | head -1; done',
                    'sh', *GL_DEPS])
    (C.WORK / 'b-tools').mkdir(exist_ok=True)
    r = sp.run(argv, capture_output=True, text=True, env={'PATH': '/usr/bin'}, timeout=120)
    (run / 'deps.txt').write_text(r.stdout + r.stderr)
    out = {}
    for line in r.stdout.splitlines():
        k, _, v = line.partition(' ')
        out[k] = v.strip()
    missing = [k for k in GL_DEPS if not out.get(k) or 'not found' in out.get(k, '') or 'No package' in out.get(k, '')]
    out['_missing'] = missing             # reported; meson setup is the real test
    return out


def preflight(run):
    """Configure stage A on one core (meson setup is a single process). Builds nothing."""
    out = C.WORK / 'b-tools'
    out.mkdir(exist_ok=True)
    sub = subprojects_copy('tools')
    src = C.WORK / 'src-stock'
    again = ['--reconfigure'] if (out / 'meson-private/coredata.dat').is_file() else []
    return [step(run, 'tools-config', sandbox(src, out, None, sub, None,
                 ['meson', 'setup', *again, *BASE, *STAGE_A, 'out', 'src']), TIMEOUT['config'], light=True)]


def budget():
    return dict(
        cpu='3 jobs by default (--jobs up to 6), nice 15, idle I/O; stage A about 5-10 min, each stage B about '
            '5-10 min at 3 jobs (summit/graphics measured about 3 + 3 min for the larger 6ef Vulkan build)',
        ram='peak about 1.5 GiB per job; the guard stops below 8 GiB MemAvailable',
        tmpfs='about 4.5 GiB in the private session scratch: two 0.42 GiB source trees, about 1 GiB stage A, '
              'about 1.2 GiB per stage B build directory and install',
        disk='under 300 MiB in summit/bridge79/glfix/out (two runtime trees) plus logs',
        network='none during the build (sandbox has no network)')


def main(argv):
    os.umask(0o077)
    C.need(os.geteuid() == os.getuid() != 0, 'run as the unprivileged user')
    cmd = argv[0] if argv else ''
    jobs = int(argv[argv.index('--jobs') + 1]) if '--jobs' in argv else 3
    C.need(1 <= jobs <= 6, 'jobs 1-6')
    if cmd == 'plan':
        print(json.dumps(dict(budget=budget(), base_options=BASE, stage_a=STAGE_A, stage_b=STAGE_B, tools=TOOLS,
                              cflags=MAKEPKG_C, ldflags=MAKEPKG_LD, version=VERSION_SHA), indent=1))
        return
    # The mount point itself holds the host lock. Never delete or replace it.
    C.need(cmd != 'clean', 'clean disabled. Private scratch disappears at session exit.')
    C.need(cmd in ('env', 'preflight', 'tools', 'stock', 'cand', 'all'), __doc__)
    if cmd == 'preflight':
        ok, why = C.light_ok()
        C.need(ok, 'preflight needs a light window or a slot: ' + why)
        C.contained('light')
    elif cmd == 'env':
        C.contained('light', 'build')
    else:
        blocked, why = C.blocked_now()
        C.need(not blocked, 'not inside a granted build slot: ' + why)
        C.contained('build')
    env = check_env()
    srcrec = check_sources()
    if cmd == 'env':
        print('build environment and sources verified')
        return
    C.WORK.mkdir(mode=0o700, exist_ok=True)
    if not (C.WORK / 'tools.ini').is_file() or (C.WORK / 'tools.ini').read_text() != INI:
        (C.WORK / 'tools.ini').write_text(INI)
    if cmd == 'preflight':
        ok, why = C.light_ok()
        C.need(ok, 'preflight needs a light window or a slot: ' + why)
        run = C.EVIDENCE / f"build-preflight-{time.strftime('%Y%m%d-%H%M%S')}"
        run.mkdir(parents=True)
        rep = dict(environment=env, deps=probe_deps(run), steps=preflight(run))
        C.dump(run / 'report.json', rep)
        print('preflight done', run, json.dumps(rep['deps']))
        return
    blocked, why = C.blocked_now()
    C.need(not blocked, 'not inside a granted build slot: ' + why)
    run = C.EVIDENCE / f"build-{cmd}-{time.strftime('%Y%m%d-%H%M%S')}"
    run.mkdir(parents=True)
    report = dict(environment=env, sources=dict(commit=srcrec['commit'], tree=srcrec['tree'],
                  patches=srcrec['patches']), options=BASE, stage_a=STAGE_A, stage_b=STAGE_B, cflags=MAKEPKG_C,
                  ldflags=MAKEPKG_LD, version=VERSION_SHA, jobs=jobs, steps=[], collected={})
    try:
        if cmd in ('tools', 'all'):
            report['steps'] += stage_tools(run, jobs)
        for v in C.VARIANTS:
            if cmd in (v, 'all'):
                steps, col = stage_driver(run, v, jobs)
                report['steps'] += steps
                report['collected'][v] = col
    finally:
        C.dump(run / 'report.json', report)
    print('done', run)


if __name__ == '__main__':
    main(sys.argv[1:])
