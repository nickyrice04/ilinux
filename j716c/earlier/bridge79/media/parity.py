#!/usr/bin/python3 -IB
"""Bounded, non-disruptive 58/79 parity for media and audio. Reads files and the journal only.

  modules            module trees under /usr/lib/modules (ELF .modinfo, no loading)
  dt                 79 boot DTB against the live 58 tree (or two DTB files)
  journal            media/audio journal events of the latest 58 and 79 boots
  compare REF CAND   two probe.py snapshots, e.g. 58 now and 79 at 205 s
  all                modules, dt and journal

Exit 0 parity, 1 regression, 2 unavailable. --save writes JSON under evidence/ only.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bridge import expect, fdt, journal, kmod  # noqa: E402

MODULES = Path('/usr/lib/modules')
REF_RELEASE, CAND_RELEASE = '7.3.0-1-58-ARCH', '7.3.0-1-79-ARCH'
SUMMIT = HERE.parents[1]
EVIDENCE = HERE / 'evidence'
# 79 changes that upstream documents, with their sources. Anything else that differs is a finding.
KNOWN_DT = {
    'perf-domain': 'floor-soc-max "perf" power domain on media engines (aurora-silicon/linux#5659)',
}
KNOWN_EVENTS_79 = {
    'sync-pending.avd:pmc-soc-vmax': 'new floor-soc-max provider waits on the unbound AVD (#5659)',
    'wp.m2m-disabled:jpeg': 'two JPEG decoder nodes per 79 (#6225), filtered by the camera rule',
}
VOLATILE = ('speaker.granted', 'speaker.withdrawn', 'speaker.safe-corner', 'gate.v2', 'selfcheck.deferred',
            'selfcheck.passed', 'wp.m2m-disabled')


def result(name, regressions, known=(), attention=(), unavailable=(), **data):
    code = 1 if regressions else 2 if unavailable else 0
    return {'check': name, 'exit': code, 'regressions': list(regressions), 'known': list(known),
            'attention': list(attention), 'unavailable': list(unavailable), **data}


# ---------------------------------------------------------------- modules
def modules(root=MODULES, ref=REF_RELEASE, cand=CAND_RELEASE, live_compat=None):
    reg, known, att, unav, rows = [], [], [], [], {}
    if not (root / ref).is_dir() or not (root / cand).is_dir():
        return result('modules', [], unavailable=[f'module tree missing under {root}'])
    for name, rel in expect.MODULES.items():
        a, b = root / ref / rel, root / cand / rel
        if not a.exists():
            unav.append(f'{name}: absent from {ref}')
            continue
        if not b.exists():
            reg.append(f'{name}: absent from {cand}')
            continue
        strings = expect.MACAUDIO_STRINGS if name == 'snd-soc-macaudio' else ()
        ia, ib = kmod.info(a, strings), kmod.info(b, strings)
        row = {'firmware_added': sorted(set(ib['firmware']) - set(ia['firmware'])),
               'firmware_removed': sorted(set(ia['firmware']) - set(ib['firmware'])),
               'parm_added': sorted(set(ib['parm']) - set(ia['parm'])),
               'parm_removed': sorted(set(ia['parm']) - set(ib['parm'])),
               'compat_added': sorted(set(kmod.of_compatibles(ib['alias'])) - set(kmod.of_compatibles(ia['alias']))),
               'compat_removed': sorted(set(kmod.of_compatibles(ia['alias'])) - set(kmod.of_compatibles(ib['alias']))),
               'depends': ib['depends'], 'signed': [ia['signed'], ib['signed']],
               'vermagic_ok': bool(ib['vermagic'] and ib['vermagic'].startswith(cand + ' '))}
        if strings:
            row['strings'] = {'58': ia['strings'], '79': ib['strings']}
            if ib['strings'] != ia['strings']:
                reg.append(f'SAFETY: macaudio control strings differ {ia["strings"]} -> {ib["strings"]}')
            if 'please_blow_up_my_speakers' not in ib['parm']:
                att.append('macaudio unlock parameter renamed or removed: re-audit the speaker gate')
        if not row['vermagic_ok']:
            reg.append(f'{name}: vermagic does not name {cand}')
        if not all(row['signed']):
            att.append(f'{name}: unsigned module in one tree')
        for fw in expect.J716C_FIRMWARE.get(name, []):
            if fw not in ib['firmware']:
                reg.append(f'{name}: no longer offers {fw}')
        if row['compat_removed']:
            reg.append(f'{name}: OF compatibles removed {row["compat_removed"]}')
        for k in ('firmware_added', 'parm_added', 'compat_added'):
            if row[k]:
                known.append(f'{name}: {k.replace("_", " ")} {row[k]}')
        if row['firmware_removed'] or row['parm_removed']:
            att.append(f'{name}: removed {row["firmware_removed"] + row["parm_removed"]}')
        rows[name] = row
    # Every compatible the live 58 media/audio nodes bind through must still be matched in 79.
    if live_compat:
        cand_compats = set(builtin_compatibles(root / cand / 'modules.builtin.modinfo'))
        for name, rel in expect.MODULES.items():
            if (root / cand / rel).exists():
                cand_compats |= set(kmod.of_compatibles(kmod.info(root / cand / rel)['alias']))
        for node, compats in sorted(live_compat.items()):
            if not set(compats) & cand_compats:
                reg.append(f'{node}: none of {compats} matched by a 79 module')
    return result('modules', reg, known, att, unav, modules=rows)


def builtin_compatibles(path):
    try:
        raw = Path(path).read_bytes().split(b'\0')
    except OSError:
        return []
    aliases = [x.split(b'.alias=', 1)[1].decode('ascii', 'replace') for x in raw if b'.alias=of:' in x]
    return kmod.of_compatibles(aliases)


def tree_compatibles(tree):
    """Enabled media and audio nodes and their compatible lists."""
    out = {}
    for compat in expect.DT_COMPATIBLES:
        for path in tree.find_exact(compat):
            if tree.enabled(path):
                out[path.rsplit('/', 1)[-1]] = tree.strings(path, 'compatible')
    return out


# ---------------------------------------------------------------- device tree
def _node_view(tree, path):
    props = {}
    for k, v in tree.nodes[path].items():
        if k in ('phandle', 'linux,phandle', 'name'):
            continue
        ref = tree.resolve(path, k)
        if ref is not None:
            props[k] = ref
        elif k in ('compatible', 'status', 'power-domain-names', 'reg-names', 'sound-name-prefix',
                   'model', 'clock-names', 'dma-names', 'firmware-name'):
            props[k] = tree.strings(path, k)
        else:
            props[k] = v.hex() if len(v) <= 64 else f'{len(v)} bytes'
    return props


def device_tree(ref_tree, cand_tree):
    reg, known, att = [], [], []
    rows = {}

    def index(tree):
        out = {}
        for compat in expect.DT_COMPATIBLES:
            for path in tree.find_exact(compat):
                out[(path.rsplit('/', 1)[-1], compat)] = path
        return out

    ref, cand = index(ref_tree), index(cand_tree)
    for key in sorted(set(ref) | set(cand)):
        node, compat = key
        if key not in cand:
            if ref_tree.enabled(ref[key]):
                reg.append(f'{node}: enabled on 58, missing on 79')
            continue
        if key not in ref:
            (att if cand_tree.enabled(cand[key]) else known).append(f'{node}: new on 79')
            continue
        a, b = _node_view(ref_tree, ref[key]), _node_view(cand_tree, cand[key])
        if ref_tree.enabled(ref[key]) != cand_tree.enabled(cand[key]):
            reg.append(f'{node}: enabled {ref_tree.enabled(ref[key])} -> {cand_tree.enabled(cand[key])}')
        diff = {k: [a.get(k), b.get(k)] for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)}
        if not diff:
            continue
        rows[node] = diff
        safety = compat in expect.DT_SAFETY
        pd = set(diff) <= {'power-domains', 'power-domain-names'}
        floor = [['floor-soc-max'], ['floor-soc-max', 0]]
        if pd and (b.get('power-domain-names') or [])[-1:] == ['perf'] and (b.get('power-domains') or [None])[-1] in floor:
            known.append(f'{node}: {KNOWN_DT["perf-domain"]}')
        elif safety:
            reg.append(f'SAFETY: {node} properties differ: {sorted(diff)}')
        else:
            att.append(f'{node}: properties differ: {sorted(diff)}')
    return result('dt', reg, known, att, nodes=len(cand), differences=rows)


# ---------------------------------------------------------------- journal
def pick_boots(boots, summarize):
    """Latest 79 boot and the nearest 58 boot after it (else before). Offsets only."""
    found = {}
    for off in sorted(boots, reverse=True):
        s = summarize(str(off))
        if s and s.get('release'):
            found.setdefault(s['release'], []).append(s)
    cands = found.get(CAND_RELEASE, [])
    refs = found.get(REF_RELEASE, [])
    if not cands or not refs:
        return None, None
    cand = cands[0]
    after = [s for s in refs if s['offset'] > cand['offset']]
    ref = min(after, key=lambda s: s['offset']) if after else max(refs, key=lambda s: s['offset'])
    return ref, cand


def compare_events(ref, cand):
    reg, known, att = [], [], []
    a, b = ref['events'], cand['events']

    def base(k):
        return k.split(':', 1)[0]

    for k, n in sorted(b.items()):
        if base(k) in ('fault.dart', 'fault.kernel', 'error.media', 'error.audio', 'fault.audio-thermal',
                       'speaker.unlocked', 'gate.not-starting', 'gate.dual', 'selfcheck.failed', 'ave.refused'):
            reg.append(f'79 journal: {k} x{n}')
        elif k not in a and k in KNOWN_EVENTS_79:
            known.append(f'{k}: {KNOWN_EVENTS_79[k]}')
        elif k not in a and not base(k).startswith(VOLATILE) and base(k) != 'selfcheck.passed':
            att.append(f'new on 79: {k} x{n}')
        elif k in a and n != a[k] and not k.startswith(VOLATILE):
            if k in KNOWN_EVENTS_79:
                known.append(f'{k}: {a[k]} -> {n}; {KNOWN_EVENTS_79[k]}')
            else:
                att.append(f'{k}: {a[k]} -> {n}')
    for k, n in sorted(a.items()):
        if k not in b and not k.startswith(VOLATILE) and base(k) != 'selfcheck.passed':
            reg.append(f'missing on 79: {k} (58 had {n})')
    for build, s in (('58', ref), ('79', cand)):
        if not s['events'].get(f'selfcheck.passed:{s["release"]}'):
            reg.append(f'SAFETY: no passing speaker self-check recorded on the {build} boot')
        if not s['events'].get('gate.v2'):
            reg.append(f'SAFETY: speaker gate did not admit v2 on the {build} boot')
    return reg, known, att


def journal_parity(boots=None, summarize=None):
    summarize = summarize or (lambda off: journal.boot_summary(off, timeout=8.0))
    boots = journal.list_boots() if boots is None else boots
    if not boots:
        return result('journal', [], unavailable=['journal unavailable'])
    ref, cand = pick_boots(boots[-40:], summarize)
    if not ref:
        return result('journal', [], unavailable=['no 58 and 79 boot pair in the journal'])
    reg, known, att = compare_events(ref, cand)
    return result('journal', reg, known, att, ref=ref, cand=cand)


# ---------------------------------------------------------------- snapshots
def compare_snapshots(ref, cand):
    reg, known, att, unav = [], [], [], []
    for name, s in (('reference', ref), ('candidate', cand)):
        if s.get('schema') != 'bridge79-media-probe/1' or 'snapshot' not in s:
            return result('compare', [], unavailable=[f'{name} is not a probe snapshot'])
    ra, ca = ref['snapshot'], cand['snapshot']
    if ref['platform']['build'] != '58' or cand['platform']['build'] not in ('58', '79'):
        unav.append('expected a 58 reference and a 58 or 79 candidate')
    na, nb = Counter(ra['engines']['names']), Counter(ca['engines']['names'])
    for name, n in sorted(na.items()):
        if nb.get(name, 0) < n:
            reg.append(f'engine {name}: {n} -> {nb.get(name, 0)}')
    extra = nb - na
    for name, n in sorted(extra.items()):
        if expect.NEW_ON.get(cand['platform']['build'], Counter()).get(name) == n:
            known.append(f'new on 79: {name} x{n}')
        else:
            att.append(f'new node name: {name} x{n}')
    if set(ra['engines']['drivers']) - set(ca['engines']['drivers']):
        reg.append(f"driver bindings lost: {sorted(set(ra['engines']['drivers']) - set(ca['engines']['drivers']))}")
    moved = sorted(n for n in set(ra['engines']['nodes']) & set(ca['engines']['nodes'])
                   if ra['engines']['nodes'][n] != ca['engines']['nodes'][n])
    if moved:
        known.append(f'/dev numbering differs on {len(moved)} nodes; consumers must resolve by name')
    if ra['audio'] != ca['audio']:
        reg.append(f"audio cards or PCMs differ: {ra['audio']} -> {ca['audio']}")
    sa, sb = ra['speaker_safety'], ca['speaker_safety']
    if sb['unlock_param'] != '0':
        reg.append(f"SAFETY: unlock parameter {sb['unlock_param']!r} on candidate")
    for key in ('result', 'board', 'card', 'amps', 'sense', 'family', 'key', 'method'):
        if sa['selfcheck'].get(key) != sb['selfcheck'].get(key):
            reg.append(f"SAFETY: self-check {key} {sa['selfcheck'].get(key)!r} -> {sb['selfcheck'].get(key)!r}")
    if sb['selfcheck'].get('kernel') != cand['platform']['release']:
        reg.append('SAFETY: candidate self-check is not bound to its own release')
    if sb['supervisor'] != 1:
        reg.append(f"speaker supervisor count {sb['supervisor']} on candidate")
    av, bv = ra['avd'], ca['avd']
    if av.get('present') and not bv.get('present'):
        reg.append('AVD node missing on candidate')
    elif bv.get('bound') and not av.get('bound'):
        att.append('AVD bound on candidate only: run live suite avd')
    ja, jb = (ref.get('journal') or {}).get('events'), (cand.get('journal') or {}).get('events')
    if ja is not None and jb is not None:
        r2, k2, a2 = compare_events({'events': ja, 'release': ref['platform']['release']},
                                    {'events': jb, 'release': cand['platform']['release']})
        # A short-lived snapshot may predate the self-check; the selfcheck rows above decide.
        reg += [x for x in r2 if not x.startswith('SAFETY: no passing') and 'gate did not' not in x]
        known += k2
        att += a2
    else:
        att.append('journal events missing from one snapshot')
    return result('compare', reg, known, att, unav)


# ---------------------------------------------------------------- CLI
def pinned_dtb(spec):
    """Load a pinned DTB only if its digest still matches the recorded boot measurement."""
    rel, digest = spec
    path = SUMMIT / rel
    try:
        blob = path.read_bytes()
    except OSError:
        return None
    import hashlib
    return fdt.parse(blob) if hashlib.sha256(blob).hexdigest() == digest else None


def save(obj, name):
    EVIDENCE.mkdir(mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=EVIDENCE, prefix='.' + name, suffix='.json')
    os.fchmod(fd, 0o644)
    with os.fdopen(fd, 'w') as f:
        json.dump(obj, f, indent=1, sort_keys=True)
        f.write('\n')
    dest = EVIDENCE / f"{name}-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.json"
    os.link(tmp, dest)
    os.unlink(tmp)
    return dest


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('what', choices=('modules', 'dt', 'journal', 'compare', 'all'))
    p.add_argument('files', nargs='*', help='compare: REF CAND; dt: optional REF.dtb CAND.dtb')
    p.add_argument('--save', action='store_true', help='write the result under evidence/')
    a = p.parse_args(argv)
    out = []
    try:
        if a.what == 'compare':
            if len(a.files) != 2:
                p.error('compare needs REF and CAND probe JSON files')
            ref, cand = (json.loads(Path(x).read_text()) for x in a.files)
            out.append(compare_snapshots(ref, cand))
        if a.what in ('modules', 'dt', 'all'):
            ref_tree = cand_tree = None
            if len(a.files) == 2 and a.what == 'dt':
                ref_tree, cand_tree = fdt.load(a.files[0]), fdt.load(a.files[1])
            else:
                ref_tree, cand_tree = pinned_dtb(expect.DTB58), pinned_dtb(expect.DTB79)
            if a.what in ('modules', 'all'):
                out.append(modules(live_compat=tree_compatibles(cand_tree) if cand_tree else None))
            if a.what in ('dt', 'all'):
                if ref_tree is None or cand_tree is None:
                    out.append(result('dt', [], unavailable=['pinned 58/79 DTBs missing or changed; '
                                                             'pass REF.dtb CAND.dtb']))
                else:
                    out.append(device_tree(ref_tree, cand_tree))
        if a.what in ('journal', 'all'):
            out.append(journal_parity())
    except (OSError, ValueError) as exc:
        out.append(result(a.what, [], unavailable=[f'{type(exc).__name__}: {exc}']))
    code = 1 if any(r['exit'] == 1 for r in out) else 2 if any(r['exit'] == 2 for r in out) else 0
    doc = {'schema': 'bridge79-media-parity/1', 'exit': code, 'results': out}
    if a.save:
        doc['saved'] = str(save(doc, f'parity-{a.what}').relative_to(HERE))
    json.dump(doc, sys.stdout, indent=1)
    sys.stdout.write('\n')
    return code


if __name__ == '__main__':
    sys.exit(main())
