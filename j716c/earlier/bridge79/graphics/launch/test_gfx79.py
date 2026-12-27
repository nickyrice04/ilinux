#!/usr/bin/python3 -IB
"""Tests for the eyelinux-gfx79 proposal in a scratch tree under graphics/scratch (fake launchers, fake probe, fake lavapipe,
scratch HOME, minimal environment). No device, no GPU, nothing outside the scratch tree is touched.

    python3 -IB launch/test_gfx79.py          # exit 0 when every case behaves as expected
"""
import hashlib
import json
import os
import shutil
import subprocess as sp
import sys
import tempfile
from pathlib import Path

WRAP = Path(__file__).resolve().parent / 'eyelinux-gfx79'
LAUNCHERS = ('eyelinux-blender', 'eyelinux-gfx', 'eyelinux-vulkan', 'eyelinux-zink')
FAKE = '''#!/bin/sh
printf '{"ran":"%s","argv":"%s","vk":"%s","gl":"%s","soft":"%s","mark":"%s"}\\n' "$(basename "$0")" "$*" \\
  "${VK_DRIVER_FILES-}" "${GALLIUM_DRIVER-}" "${LIBGL_ALWAYS_SOFTWARE-}" "${EYELINUX_GFX79-}"
'''
PROBE = '''import json, sys, time
from pathlib import Path
c = json.loads((Path(__file__).parent / 'probe.case').read_text())
if c.get('sleep'):
    time.sleep(c['sleep'])
print(c.get('raw', json.dumps(c.get('out', {}))))
sys.exit(c.get('exit', 0))
'''


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def setup(t):
    (t / 'bin').mkdir(parents=True)
    for n in LAUNCHERS:
        (t / 'bin' / n).write_text(FAKE)
        (t / 'bin' / n).chmod(0o755)
    (t / 'cmd').write_text(FAKE)
    (t / 'cmd').chmod(0o755)
    (t / 'pins.json').write_text(json.dumps({'launchers': {n: {'sha256': sha(t / 'bin' / n)} for n in LAUNCHERS}}))
    (t / 'probe.py').write_text(PROBE)
    (t / 'lvp.so').write_bytes(b'fake lavapipe')
    (t / 'lvp.json').write_text(json.dumps({'ICD': {'library_path': str(t / 'lvp.so')}}))
    (t / 'fallback.json').write_text(json.dumps({'lvp_so': str(t / 'lvp.so'), 'lvp_icd': str(t / 'lvp.json'),
                                                 'lvp_sha256': sha(t / 'lvp.so')}))
    (t / 'home').mkdir()


def probe(t, exit=0, build='79', status='untested', failed=(), **kw):
    c = {'exit': exit, 'out': {'build': build, 'runtime': {'status': status}, 'failed': list(failed),
                               'verdict': 'pass' if exit == 0 else 'regression'}}
    c.update(kw)
    (t / 'probe.case').write_text(json.dumps(c))


def run(t, *args):
    env = {'HOME': str(t / 'home'), 'PATH': '/usr/bin', 'VK_DRIVER_FILES': 'orig', 'LANG': 'C.UTF-8'}
    r = sp.run([str(WRAP), '--test-root', str(t), *args], stdout=sp.PIPE, stderr=sp.PIPE, text=True, env=env,
               timeout=20)
    try:
        out = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else None
    except ValueError:
        out = None
    return r.returncode, out, r.stderr.strip()


def main():
    scratch = Path(__file__).resolve().parents[1] / 'scratch'
    scratch.mkdir(exist_ok=True)
    t = Path(tempfile.mkdtemp(prefix='b79g-launch-', dir=str(scratch)))
    rows = []

    def check(name, ok, detail=''):
        rows.append(ok)
        print(f'{"ok  " if ok else "FAIL"} {name:58s} {str(detail)[:110]}')
    try:
        setup(t)
        L = 'eyelinux-blender'
        probe(t, build='58', status='reference')
        rc, o, e = run(t, L, '--x')
        check('T1 58: launcher runs unchanged', rc == 0 and o and o['ran'] == L and o['vk'] == 'orig' and not o['mark'],
              o)
        probe(t, status='qualified')
        rc, o, e = run(t, L)
        check('T2 79 qualified: launcher runs unchanged', rc == 0 and o['ran'] == L and o['vk'] == 'orig', o)
        probe(t, status='untested')
        rc, o, e = run(t, L, 'file.blend')
        check('T3 79 untested: CPU fallback', rc == 0 and o['ran'] == L and o['vk'] == str(t / 'lvp.json') and
              o['gl'] == 'zink' and o['soft'] == '1' and o['argv'] == 'file.blend' and 'CPU rendering' in e, (o, e))
        probe(t, exit=1, status='failed', failed=['runtime.latest_gpu_run'])
        rc, o, e = run(t, L)
        check('T4 79 failed GPU run: CPU fallback', rc == 0 and o['mark'] == 'cpu', e)
        probe(t, sleep=8)
        rc, o, e = run(t, L)
        check('T5 probe timeout: CPU fallback', rc == 0 and o['mark'] == 'cpu', e)
        probe(t, raw='not json')
        rc, o, e = run(t, L)
        check('T6 probe garbage: CPU fallback', rc == 0 and o['mark'] == 'cpu', e)
        probe(t, exit=2, build=None, status=None, failed=['kernel.pinned'])
        rc, o, e = run(t, L)
        check('T7 kernel 80 (not pinned): CPU fallback', rc == 0 and o['mark'] == 'cpu', e)
        probe(t, status='untested')
        rc, o, e = run(t, '--policy', 'refuse', L)
        check('T8 policy refuse: exit 3, nothing runs', rc == 3 and o is None and 'refused' in e, e)
        rc, o, e = run(t, '--policy', 'gpu', L)
        check('T9 policy gpu: runs unchanged with a warning', rc == 0 and o['vk'] == 'orig' and 'NOT qualified' in e, e)
        rc, o, e = run(t, 'eyelinux-vulkan', '--', str(t / 'cmd'), 'arg1')
        check('T10 eyelinux-vulkan on 79: command runs directly on CPU', rc == 0 and o['ran'] == 'cmd' and
              o['argv'] == 'arg1' and o['mark'] == 'cpu', o)
        rc, o, e = run(t, '--check', L)
        check('T11 --check: decision only', rc == 0 and o['action'] == 'cpu' and 'ran' not in o and
              'VK_DRIVER_FILES' in o['env_changes'], o)
        rc, o, e = run(t, 'eyelinux-unknown')
        check('T12 unknown launcher: refused', rc == 2 and o is None, e)
        (t / 'lvp.so').write_bytes(b'changed lavapipe')
        rc, o, e = run(t, L)
        check('T13 lavapipe changed: refused, nothing runs', rc == 2 and o is None and 'lavapipe' in e, e)
        (t / 'lvp.so').write_bytes(b'fake lavapipe')
        probe(t, build='58', status='reference')
        (t / 'bin' / L).write_text(FAKE + '# changed\n')
        rc, o, e = run(t, L)
        check('T14 launcher changed: refused even on 58', rc == 2 and o is None and 'differs' in e, e)
        (t / 'bin' / L).write_text(FAKE)
        (t / 'bin' / 'real-gfx').write_text(FAKE)
        (t / 'bin' / 'eyelinux-gfx').unlink()
        os.symlink(t / 'bin' / 'real-gfx', t / 'bin' / 'eyelinux-gfx')
        rc, o, e = run(t, 'eyelinux-gfx')
        check('T15 launcher replaced by a symlink: refused', rc == 2 and o is None, e)
        rc, o, e = run(t, L)
        check('T16 back to the pinned state: runs', rc == 0 and o['ran'] == L, o)
        shim = t / 'shims'
        r = sp.run([str(WRAP.parent / 'mkshims'), str(shim)], stdout=sp.PIPE, stderr=sp.PIPE, text=True)
        names = sorted(p.name for p in shim.iterdir()) if shim.is_dir() else []
        check('T17 mkshims writes one shim per pinned launcher', r.returncode == 0 and len(names) == 9 and
              all(str(WRAP) in (shim / n).read_text() for n in names), names[:3])
        r = sp.run([str(WRAP.parent / 'mkshims'), str(shim)], stdout=sp.PIPE, stderr=sp.PIPE, text=True)
        check('T18 mkshims refuses a non-empty directory', r.returncode == 2, r.stderr.strip())
    finally:
        shutil.rmtree(t, ignore_errors=True)
    print(f'{sum(rows)}/{len(rows)} launcher cases as expected')
    return 0 if all(rows) else 1


if __name__ == '__main__':
    sys.exit(main())
