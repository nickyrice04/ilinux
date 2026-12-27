#!/usr/bin/python3 -IB
"""Routing verifier: did a launched process load only the intended private Mesa build?

  route.py check RUN_DIR VARIANT [--shim]     verify RUN_DIR/ld/ld.* (LD_DEBUG=libs) and RUN_DIR/maps*.txt
  route.py show RUN_DIR                        list the shared objects each process initialised

The private and the installed libgallium share the soname libgallium-26.3.0-devel.so, libEGL_mesa,
libgbm and dri_gbm likewise. A process can therefore end up with the installed driver behind a private
vendor library (no LD_LIBRARY_PATH), or with both. Routing is accepted only when, in every process that
initialised any Mesa object:

  * every Mesa object (libgallium-*, libEGL_mesa*, libGLX_mesa*, libgbm*, dri_gbm, *_dri, the drm-shim,
    libglapi*) came from /opt/glfix/<variant>/, is listed in that variant's inventory, and no Mesa object
    came from anywhere else (the installed /usr/lib copies in particular);
  * the process that created a GL context initialised libEGL_mesa and libgallium from there;
  * in shim mode the drm-shim was preloaded from there.

/opt/glfix/<variant> is where launch.py binds out/<variant> (read-only, verified against the inventory
just before launch), so the path in the dynamic loader's log names the variant. Pure functions; the
negative controls (installed driver, private vendor library without LD_LIBRARY_PATH) must fail here.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

MESA_RX = re.compile(r'/(libgallium-[^/]*\.so|libEGL_mesa\.so[.0-9]*|libGLX_mesa\.so[.0-9]*|libgbm\.so[.0-9]*'
                     r'|dri_gbm\.so|[^/]*_dri\.so|libasahi_noop_drm_shim\.so|libglapi\.so[.0-9]*)$')
SANDBOX_ROOT = '/opt/glfix'
INIT_RX = re.compile(r'^\s*\d+:\s+calling init: (\S+)\s*$')
TRY_RX = re.compile(r'^\s*\d+:\s+trying file=(\S+)\s*$')


def parse_ld(text):
    """Objects whose initialisers ran (in order), from one LD_DEBUG=libs output file."""
    return [m.group(1) for m in map(INIT_RX.match, text.splitlines()) if m]


def parse_maps(text):
    return sorted({l.split()[-1] for l in text.splitlines() if len(l.split()) >= 6 and l.split()[-1].startswith('/')
                   and '.so' in l.split()[-1]})


def mesa_objects(paths):
    return [p for p in paths if MESA_RX.search(p)]


def check_process(paths, variant, inventory, need_gl, shim):
    """Problems for one process (empty: routed correctly). paths: initialised or mapped objects."""
    root = f'{SANDBOX_ROOT}/{variant}/'
    problems = []
    mesa = mesa_objects(paths)
    for p in mesa:
        if not p.startswith(root):
            problems.append(f'Mesa object outside {root}: {p}')
        elif p[len(root):] not in inventory['files']:
            problems.append(f'Mesa object not in the {variant} inventory: {p}')
    for p in paths:
        if p.startswith(SANDBOX_ROOT + '/') and not p.startswith(root):
            problems.append(f'object from another variant: {p}')
    if need_gl and mesa:
        if not any(re.search(r'/libEGL_mesa\.so[.0-9]*$', p) and p.startswith(root) for p in mesa):
            problems.append(f'libEGL_mesa not loaded from {root}')
        if not any(re.search(r'/libgallium-[^/]*\.so$', p) and p.startswith(root) for p in mesa):
            problems.append(f'libgallium not loaded from {root}')
    if shim and mesa and not any(p == root + 'usr/lib/libasahi_noop_drm_shim.so' for p in paths):
        problems.append('drm-shim not preloaded from ' + root)
    return problems


def check_run(run, variant, inventory, shim=False, need_gl=True):
    """Verify every LD_DEBUG file and every maps snapshot of a run directory. Returns a report dict."""
    run = Path(run)
    procs = {}
    for f in sorted((run / 'ld').glob('ld.*')):
        procs['ld:' + f.name.split('.', 1)[1]] = parse_ld(f.read_text(errors='replace'))
    for f in sorted(run.glob('maps*.txt')):
        procs['maps:' + f.name] = parse_maps(f.read_text(errors='replace'))
    rep = dict(variant=variant, shim=shim, processes=len(procs), with_mesa=0, problems={}, mesa_objects=set())
    for name, paths in procs.items():
        mesa = mesa_objects(paths)
        if not mesa:
            continue
        rep['with_mesa'] += 1
        rep['mesa_objects'].update(mesa)
        # maps snapshots may be taken before the vendor library is loaded: require GL only from ld logs
        # of processes that loaded libEGL_mesa, and from maps snapshots that show it.
        egl = any('libEGL_mesa' in p for p in mesa)
        pr = check_process(paths, variant, inventory, need_gl and egl, shim)
        if need_gl and not egl and any('libgallium' in p or 'libgbm' in p for p in mesa):
            pr.append('Mesa objects without libEGL_mesa (unexpected loader path)')
        if pr:
            rep['problems'][name] = pr
    rep['mesa_objects'] = sorted(rep['mesa_objects'])
    if rep['with_mesa'] == 0:
        rep['problems']['-'] = ['no process loaded any Mesa object: nothing to verify (no log, or GL never initialised)']
    rep['ok'] = not rep['problems']
    return rep


def main(argv):
    if len(argv) >= 3 and argv[0] == 'check':
        import inventory
        rep = check_run(argv[1], argv[2], inventory.load(argv[2]), shim='--shim' in argv)
        print(json.dumps(rep, indent=1))
        sys.exit(0 if rep['ok'] else 1)
    elif len(argv) == 2 and argv[0] == 'show':
        for f in sorted((Path(argv[1]) / 'ld').glob('ld.*')):
            print(f.name, *mesa_objects(parse_ld(f.read_text(errors='replace'))), sep='\n  ')
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
