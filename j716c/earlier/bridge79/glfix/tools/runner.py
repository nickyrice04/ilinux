#!/usr/bin/python3 -IB
"""Test runner for the private builds: routing probes, glmatrix and the relevant piglit tests, stock vs cand.

  runner.py routing                          probes: stock and cand must route privately; the installed driver
                                             and cand --mixed (soname hazard) must be rejected -> evidence/routing.json
  runner.py glmatrix MODE [--scenes a,b] [--chip C] [--repeat]
                                             all 37 scenes (or a subset), stock then cand (then stock again with
                                             --repeat: the noise floor), one launch each; compare
  runner.py piglit MODE [--chip C]           the 14 arb_clear_buffer_object / arb_query_buffer_object tests, one
                                             launch per test and variant; compare
  runner.py compare-glmatrix RUN_DIR         recompute the comparison of an earlier glmatrix run

MODE is shim (CPU only, no device node; label every result "shim, not hardware") or gpu (refused by launch.py
unless windows.json grants a GPU slot; shared lock, AC, start below 60 C, stop at 75 C, new kernel lines kept).
Every launch checks the inventory before and after, the routing afterwards (tools/route.py), and, for
glmatrix, that GL_VERSION carries the private tag. Results: evidence/runs/<kind>-<mode>-<time>/.
"""
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import launch as L  # noqa: E402

TARGET = {'copies': 'clear_buffer_object on M5 (patch 0001)', 'queries_sync': 'query buffer object results (patch 0002)'}
PATTERNS = [   # driver diagnostics (as summit/graphics/src/lab/gfx.py classifies them)
    ('no-proven-encoding', re.compile(r'has no proven native( descriptor)? (encoding|geometry)')),
    ('dropping-batch', re.compile(r'dropping work: batch')),
    ('dropping-render', re.compile(r'dropping a render whose')),
    ('draw-outside-profile', re.compile(r'draw exceeds the native')),
    ('mesa-error', re.compile(r'MESA: error')),
    ('shim-refused', re.compile(r'^shim: .*(refus|reject)', re.I)),
    ('gpu-fault', re.compile(r'(GPU|gpu) (fault|timeout|hang|lost)')),
]
PIGLIT_TESTS = [f'arb_clear_buffer_object-{t}' for t in (
    'formats', 'invalid-internal-format', 'invalid-size', 'mapped', 'no-bound-buffer', 'null-data',
    'sub-invalid-size', 'sub-mapped', 'sub-overlap', 'sub-simple', 'unaligned', 'zero-size')] + \
    ['arb_query_buffer_object-qbo', 'arb_query_buffer_object-coherency']
PIGLIT_ROOT = C.OUT / 'piglit'     # built by tools/piglit.py: bin/, lib/, and the waffle prefix in waffle/


GPU_KERNEL_RX = re.compile(r'2302600000\.gpu|aurora|asahi|drm', re.I)   # GPU lines as summit/graphics counts them


def after_launch(rec):
    """Stop a campaign at the first sign of trouble: a new GPU kernel line, a guard stop or a routing failure."""
    new = [l for l in rec.get('kernel_new') or [] if GPU_KERNEL_RX.search(l)]
    C.need(not new, f"new GPU kernel lines after {rec['run']}: {new[:3]} (campaign stopped)")
    C.need('stop' in rec and rec['stop'] is None, f"guard stop or missing completion in {rec['run']}")
    C.need(rec['routing']['ok'], f"routing failed in {rec['run']}: {rec['routing']['problems']}")
    C.need(rec.get('inventory_after') == 'verified', f"tree changed during {rec['run']}")
    return rec


def classify(text):
    counts = {}
    for line in text.splitlines():
        for key, rx in PATTERNS:
            if rx.search(line):
                counts[key] = counts.get(key, 0) + 1
    return counts


def per_scene_diag(output):
    """Driver messages attributed to the scene that was running ('glmatrix: begin <scene>' markers)."""
    cur, by = '-', {}
    for line in output.splitlines():
        m = re.match(r'glmatrix: begin (\S+)', line)
        if m:
            cur = m.group(1)
            continue
        c = classify(line)
        for k, v in c.items():
            by.setdefault(cur, {})[k] = by.setdefault(cur, {}).get(k, 0) + v
    return by


SCENES = tuple("""clear_scissor tri_smooth varyings_8 varyings_16 varyings_24 interp_mix indexed_restart
instanced tex_sample tex_mipmap srgb rt_formats mrt blend dual_source depth stencil stencil_export msaa
ubo_std140 compute_ssbo compute_image xfb geometry tessellation shadow clip_cull points lines polygon_line
layered depth_clamp queries_sync copies persistent_mdi tex_targets compressed""".split())


def read_row(text):
    def fields(pairs):
        row = dict(pairs)
        C.need(len(row) == len(pairs), 'duplicate field in result')
        return row
    C.need(len(text) <= 64 * 1024, 'oversized test result')
    try:
        row = json.loads(text, object_pairs_hook=fields,
                         parse_constant=lambda _: C.need(False, 'non-finite test result'))
    except (ValueError, RecursionError):
        C.need(False, 'malformed test result')
    C.need(isinstance(row, dict), 'bad result shape')
    return row


def requested_scenes(value):
    names = tuple(value.split(',')) if value else SCENES
    C.need(len(set(names)) == len(names) and set(names) <= set(SCENES), 'invalid glmatrix selection')
    return names


def parse_glmatrix(output):
    head, scenes = None, {}
    for line in output.splitlines():
        if not line.startswith('{'):
            continue
        row = read_row(line)
        if 'glmatrix' in row:
            C.need(head is None and 'scene' not in row and row['glmatrix'] == '1.0', 'bad glmatrix header')
            head = row
            continue
        name = row.get('scene')
        C.need(head is not None and name in SCENES and name not in scenes, 'unexpected glmatrix result')
        scenes[name] = row
    C.need(head is not None, 'missing glmatrix header')
    return head, scenes


def complete_matrix(head, rows, selection, rc):
    """A comparison may include legitimate driver failures. It may never silently omit a test."""
    C.need(tuple(rows) == requested_scenes(selection), 'missing or reordered glmatrix results')
    tag = '(git-' + C.VERSION_SHA + ')'
    C.need(isinstance(head.get('version'), str) and tag in head['version'] and
           isinstance(head.get('renderer'), str) and head['renderer'].strip(), 'unidentified glmatrix build')
    for name, row in rows.items():
        status, checks = row.get('status'), row.get('checks')
        C.need(status in ('pass', 'fail', 'skip') and isinstance(checks, list) and len(checks) == 2 and
               all(type(v) is int and v >= 0 for v in checks), 'incomplete glmatrix scene ' + name)
        if status == 'pass':
            C.need(checks[0] and not checks[1], 'no successful verification in ' + name)
            if name != 'queries_sync':
                C.need(re.fullmatch('[0-9a-f]{64}', row.get('sha256') or ''), 'missing image hash in ' + name)
            if name == 'copies':
                C.need(checks[0] >= 5 and row.get('clear_buffer_bad_words') == 0, 'missing buffer clear proof')
            if name == 'queries_sync':
                C.need(row.get('bad_results') == 0 and row.get('samples_passed') == 800 and
                       row.get('samples_via_query_buffer') == 800, 'missing query copy proof')
    C.need(type(rc) is int and rc == int(any(r['status'] == 'fail' for r in rows.values())),
           'glmatrix exit disagrees with results')


def glmatrix_variant(base, variant, mode, chip, scenes):
    requested_scenes(scenes)
    C.need(C.sha(C.GLMATRIX) == C.GLMATRIX_SHA, 'glmatrix binary is not the recorded b7ce5a8e build')
    run = base / variant
    (run / 'img').mkdir(parents=True, exist_ok=True)
    argv = ['/opt/bin/glmatrix', '--timeout', '20', '--dump', '/run/glfix/img'] + (['--scene', scenes] if scenes else [])
    rec = after_launch(L.launch(variant, mode, argv, run=run, chip=chip, binds=[(C.GLMATRIX, '/opt/bin/glmatrix')],
                                timeout=600))
    out = (run / 'output.txt').read_text(errors='replace')
    head, sc = parse_glmatrix(out)
    complete_matrix(head, sc, scenes, rec['rc'])
    rec.update(renderer=head.get('renderer'), version=head.get('version'),
               private_tag=('git-' + C.VERSION_SHA) in (head.get('version') or ''),
               statuses={k: v['status'] for k, v in sc.items()}, diag=per_scene_diag(out))
    C.dump(run / 'result.json', dict(rec, scenes=sc))
    return rec, sc


def compare_glmatrix(a, b, noise=None):
    """a, b: per-scene dicts (stock, cand). noise: scenes that differ between two stock runs."""
    rows, unexpected = {}, []
    noise = noise or set()
    for s in sorted(set(a) | set(b)):
        x, y = a.get(s, {}), b.get(s, {})
        same = x.get('status') == y.get('status') and x.get('sha256') == y.get('sha256')
        rows[s] = dict(stock=x.get('status'), cand=y.get('status'), same_status=x.get('status') == y.get('status'),
                       same_hash=x.get('sha256') == y.get('sha256'), noisy=s in noise)
        if s in TARGET:
            for k in ('reason', 'clear_buffer_bad_words', 'samples_passed', 'samples_via_query_buffer', 'bad_results'):
                if k in x or k in y:
                    rows[s][k] = [x.get(k), y.get(k)]
        elif not same and s not in noise:
            unexpected.append(s)
    return rows, unexpected


def noise_scenes(a, b):
    return {s for s in set(a) | set(b) if (a.get(s, {}).get('status'), a.get(s, {}).get('sha256')) !=
            (b.get(s, {}).get('status'), b.get(s, {}).get('sha256'))}


def run_glmatrix(mode, chip, scenes, repeat):
    base = C.EVIDENCE / 'runs' / f"glmatrix-{mode}-{time.strftime('%Y%m%d-%H%M%S')}"
    base.mkdir(parents=True)
    recs, sc = {}, {}
    order = ['stock', 'cand'] + (['stock-repeat'] if repeat else [])
    for v in order:
        variant = v.split('-')[0]
        r, s = glmatrix_variant(base, variant, mode, chip, scenes) if v == variant else \
            glmatrix_variant_repeat(base, variant, mode, chip, scenes)
        recs[v], sc[v] = r, s
    summary = summarize_glmatrix(base, mode, chip, recs, sc)
    print(json.dumps(summary, indent=1))
    return summary


def glmatrix_variant_repeat(base, variant, mode, chip, scenes):
    rec, sc = glmatrix_variant(base / 'repeat', variant, mode, chip, scenes)
    return rec, sc


def summarize_glmatrix(base, mode, chip, recs, sc):
    noise = noise_scenes(sc['stock'], sc['stock-repeat']) if 'stock-repeat' in sc else None
    rows, unexpected = compare_glmatrix(sc['stock'], sc['cand'], noise)
    diag = {v: {s: recs[v]['diag'].get(s, {}) for s in TARGET} for v in recs}
    routing = {v: recs[v]['routing']['ok'] for v in recs}
    tags = {v: recs[v]['private_tag'] for v in recs}
    summary = dict(kind='glmatrix', mode=mode, label='shim, not hardware' if mode == 'shim' else 'hardware',
                   chip=chip if mode == 'shim' else None, renderer={v: recs[v]['renderer'] for v in recs},
                   version={v: recs[v]['version'] for v in recs}, private_tag=tags, routing=routing,
                   rc={v: recs[v]['rc'] for v in recs}, stop={v: recs[v]['stop'] for v in recs},
                   inventory_after={v: recs[v].get('inventory_after') for v in recs},
                   target=rows and {s: rows.get(s) for s in TARGET}, target_diagnostics=diag,
                   scenes=len(rows), unexpected_differences=unexpected,
                   noise_floor=sorted(noise) if noise is not None else 'not measured (no --repeat)',
                   status_counts={v: count(recs[v]['statuses']) for v in recs})
    if mode == 'gpu':
        summary['kernel_new'] = {v: recs[v].get('kernel_new') for v in recs}
        summary['stock_vs_installed'] = installed_baseline_diff(sc['stock'])
    C.dump(base / 'summary.json', dict(summary, rows=rows))
    return summary


# The installed driver on the GPU, recorded by summit/graphics (read only): all scenes at 09:08 (glmatrix bbe0b2e2,
# which differs from b7ce5a8e only in the copies scene) and copies + queries_sync at 09:16 (b7ce5a8e).
INSTALLED_RUNS = [C.GRAPHICS / 'runs/glmatrix-sysnative-20261221-090837',
                  C.GRAPHICS / 'runs/glmatrix-retest-sysnative-20261221-091615']


def installed_baseline_diff(stock):
    """Scenes where the stock control on the GPU differs (status or image hash) from the installed driver."""
    base = {}
    for d in INSTALLED_RUNS:
        base.update(parse_glmatrix((d / 'stdout.txt').read_text())[1])
    return {s: dict(installed=[base[s].get('status'), base[s].get('sha256')],
                    stock=[stock.get(s, {}).get('status'), stock.get(s, {}).get('sha256')])
            for s in sorted(base) if (base[s].get('status'), base[s].get('sha256')) !=
            (stock.get(s, {}).get('status'), stock.get(s, {}).get('sha256'))}


def count(statuses):
    out = {}
    for v in statuses.values():
        out[v] = out.get(v, 0) + 1
    return out


# ------------------------------------------------------------------------------------------------ piglit
def piglit_result(output):
    res, subs = None, {}
    valid = ('pass', 'fail', 'skip', 'warn')
    for line in output.splitlines():
        if line.startswith('PIGLIT: '):
            j = read_row(line[8:])
            C.need(res is None, 'piglit result after completion')
            if 'result' in j:
                C.need(j['result'] in valid and 'subtest' not in j, 'bad piglit result')
                res = j['result']
            elif 'subtest' in j:
                partial = j['subtest']
                C.need(isinstance(partial, dict) and partial and len(partial) + len(subs) <= 16384, 'bad subtest row')
                for k, v in partial.items():
                    C.need(k and k not in subs and v in valid, 'bad or duplicate piglit subtest')
                    subs[k] = v
            else:
                C.need('enumerate subtests' in j, 'unknown piglit result')
    return res, subs


def complete_piglit(output, rc):
    result, subs = piglit_result(output)
    C.need(result and type(rc) is int and rc == int(result == 'fail'), 'missing or contradictory piglit exit')
    C.need(result == 'fail' or 'fail' not in subs.values(), 'piglit omitted a failed subtest')
    return result, subs


def run_piglit(mode, chip):
    C.need((PIGLIT_ROOT / 'inventory.json').is_file(), 'build piglit first (tools/piglit.py build)')
    import piglit as P
    bad = P.verify()
    C.need(not bad, f'out/piglit does not match its inventory: {bad[:5]}')
    base = C.EVIDENCE / 'runs' / f"piglit-{mode}-{time.strftime('%Y%m%d-%H%M%S')}"
    table = {}
    try:
        for v in C.VARIANTS:
            for t in PIGLIT_TESTS:
                run = base / v / t
                rec = L.launch(v, mode, [f'/opt/piglit/bin/{t}', '-auto', '-fbo'], run=run, chip=chip,  # checked below
                               binds=[(PIGLIT_ROOT, '/opt/piglit')], libs=['/opt/piglit/lib', '/opt/piglit/waffle/lib'],
                               extra={'PIGLIT_PLATFORM': 'surfaceless_egl', 'WAFFLE_PLATFORM': 'surfaceless_egl'},
                               timeout=120)
                out = (run / 'output.txt').read_text(errors='replace')
                res, subs = complete_piglit(out, rec['rc'])
                table.setdefault(t, {})[v] = dict(result=res, rc=rec['rc'], stop=rec['stop'], routing=rec['routing']['ok'],
                                                  subtests=subs, diag=classify(out))
                after_launch(rec)
    finally:
        if base.is_dir():
            C.dump(base / 'table.json', table)    # kept even when a campaign stops early
    changed = {t: {v: r['result'] for v, r in by.items()} for t, by in table.items()
               if by['stock']['result'] != by['cand']['result']}
    summary = dict(kind='piglit', mode=mode, label='shim, not hardware' if mode == 'shim' else 'hardware',
                   chip=chip if mode == 'shim' else None, piglit=P.PIGLIT_COMMIT_INFO(),
                   results={t: {v: r['result'] for v, r in by.items()} for t, by in table.items()},
                   changed=changed, routing_all_ok=all(r['routing'] for by in table.values() for r in by.values()),
                   diagnostics={t: {v: r['diag'] for v, r in by.items()} for t, by in table.items()})
    C.dump(base / 'summary.json', dict(summary, table=table))
    print(json.dumps(summary, indent=1))
    return summary


# ------------------------------------------------------------------------------------------------ routing
def run_routing():
    base = C.EVIDENCE / 'runs' / f"routing-{time.strftime('%Y%m%d-%H%M%S')}"
    cases = [('stock', False, True), ('cand', False, True), ('system', False, False), ('cand', True, False)]
    out = {}
    for variant, mixed, want_ok in cases:
        name = variant + ('-mixed' if mixed else '')
        rec = L.launch(variant, 'probe', ['/usr/bin/python3', '-I', '-c', L.PROBE], run=base / name, mixed=mixed,
                       timeout=60)
        out[name] = dict(rc=rec['rc'], routing_ok=rec['routing']['ok'], expected_ok=want_ok,
                         as_expected=rec['rc'] == 0 and rec['routing']['ok'] == want_ok,
                         mesa_objects=rec['routing']['mesa_objects'], problems=rec['routing']['problems'])
    rep = dict(cases=out, ok=all(c['as_expected'] for c in out.values()), run=str(base))
    C.dump(C.EVIDENCE / 'routing.json', rep)
    print(json.dumps(rep, indent=1))
    return rep


def main(argv):
    opt = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d
    cmd = argv[0] if argv else ''
    if cmd == 'routing':
        sys.exit(0 if run_routing()['ok'] else 1)
    elif cmd == 'glmatrix' and len(argv) >= 2:
        run_glmatrix(argv[1], opt('--chip', 'g17s-kernel'), opt('--scenes', ''), '--repeat' in argv)
    elif cmd == 'piglit' and len(argv) >= 2:
        run_piglit(argv[1], opt('--chip', 'g17s-kernel'))
    elif cmd == 'compare-glmatrix' and len(argv) == 2:
        base = Path(argv[1])
        recs, sc = {}, {}
        for v, d in (('stock', base / 'stock'), ('cand', base / 'cand'), ('stock-repeat', base / 'repeat/stock')):
            if (d / 'result.json').is_file():
                r = json.loads((d / 'result.json').read_text())
                sc[v] = r.pop('scenes')
                recs[v] = r
        mode = recs['stock']['mode']
        print(json.dumps(summarize_glmatrix(base, mode, recs['stock'].get('chip'), recs, sc), indent=1))
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
