#!/usr/bin/python3 -IB
"""Collect the build 58 GPU reference values that summit/graphics recorded, into refs/ref58.json.

    nice -n 19 python3 -IB tools/ref58.py

Read-only toward summit/graphics. For glmatrix it keeps per-scene status and image/buffer SHA-256 of the 09:08 GPU
runs with the corrected `copies` and `queries_sync` from the 09:16 retest (binary b7ce5a8e). For Godot and Blender it
decodes every successful proof.png of the system-driver configurations with the lab's own PNG reader and keeps the
SHA-256 of the pixels (PNG files differ by metadata only). A configuration whose launches disagree keeps all digests.
"""
from pathlib import Path
import hashlib, json, sys

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT.parents[1] / 'graphics'
sys.path.insert(0, str(LAB / 'src/lab'))
sys.dont_write_bytecode = True
import png  # noqa: E402  (summit/graphics/src/lab/png.py, standard library only)

GLM = {'zink': ('glmatrix-syszink-20261221-090833', 'glmatrix-retest-syszink-20261221-091613'),
       'native': ('glmatrix-sysnative-20261221-090837', 'glmatrix-retest-sysnative-20261221-091615')}
APPS = ('godot:sys:forward_plus', 'godot:sys:mobile', 'godot:sys:compat', 'godot:sys:compat-zink',
        'blender:sys:vulkan', 'blender:sys:gl-zink', 'gfxsel:launcher:vulkan', 'gfxsel:launcher:zink')


def scenes(run):
    out, head = {}, None
    for line in (LAB / 'runs' / run / 'stdout.txt').read_text(errors='replace').splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if 'glmatrix' in d:
            head = {k: d.get(k) for k in ('renderer', 'version', 'max_samples')}
        elif 'scene' in d:
            out[d['scene']] = {'status': d['status'], 'sha256': d.get('sha256')}
    return head, out


def glmatrix():
    res = {}
    for path, (main, retest) in GLM.items():
        head, sc = scenes(main)
        _, re = scenes(retest)
        sc.update(re)          # corrected copies scene and the repeated queries_sync
        res[path] = {'renderer': head, 'runs': [main, retest], 'binary': 'b7ce5a8e (retest) / bbe0b2e2 (main)',
                     'pass': sum(1 for v in sc.values() if v['status'] == 'pass'), 'scenes': sc}
    return res


def apps():
    found = {c: {} for c in APPS}
    sizes = {}
    for res in sorted((LAB / 'runs').glob('apps-*/*/result.json')):
        try:
            d = json.loads(res.read_text())
        except ValueError:
            continue
        cfg = d.get('cfg')
        if cfg not in found or d.get('verdict') != 'ok':
            continue
        p = res.parent / 'proof.png'
        if not p.is_file():
            continue
        w, h, px = png.read(p)[:3]
        dig = hashlib.sha256(b'%dx%d:' % (w, h) + bytes(px)).hexdigest()[:16]
        found[cfg].setdefault(dig, []).append(res.parent.parent.name + '/' + res.parent.name)
        sizes[cfg] = f'{w}x{h}'
        if (d.get('blender') or {}).get('digest'):
            found[cfg].setdefault('blender_digest', set()).add(d['blender']['digest'][:16])
    out = {}
    for cfg, v in found.items():
        bd = sorted(v.pop('blender_digest', set()))
        out[cfg] = {'pixel_sha256_16': {k: len(r) for k, r in v.items()}, 'size': sizes.get(cfg),
                    'example_runs': sorted({x for r in v.values() for x in r})[:3]}
        if bd:
            out[cfg]['blender_digest_16'] = bd
    return out


def main():
    ref = {'schema': 1, 'build': '58', 'kernel': '7.3.0-1-58-ARCH', 'source': 'summit/graphics/runs (read only)',
           'mesa': 'd1c183b2c39 (installed)', 'glmatrix': glmatrix(), 'apps': apps()}
    (ROOT / 'refs').mkdir(exist_ok=True)
    text = json.dumps(ref, indent=1, sort_keys=True) + '\n'
    (ROOT / 'refs/ref58.json').write_text(text)
    for path, g in ref['glmatrix'].items():
        print(f"glmatrix {path}: {g['pass']}/{len(g['scenes'])} pass, failing "
              f"{sorted(k for k, v in g['scenes'].items() if v['status'] != 'pass')}")
    for cfg, a in ref['apps'].items():
        print(f"{cfg}: {a['pixel_sha256_16']} {a.get('blender_digest_16', '')}")
    print('wrote refs/ref58.json', hashlib.sha256(text.encode()).hexdigest()[:16])


if __name__ == '__main__':
    main()
