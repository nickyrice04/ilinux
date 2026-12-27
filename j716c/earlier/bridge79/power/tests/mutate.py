#!/usr/bin/python3 -IB
"""Mutation check: weaken one rule at a time in a private copy; the offline tests must fail.

  nice -n 19 python3 -IB tests/mutate.py            # all mutants, about 4 minutes on one core
  nice -n 19 python3 -IB tests/mutate.py -k drift   # mutants whose name contains "drift"

Each copy lives under scratch/mut-*/ in this folder and is removed afterwards. The live tree
is never modified. Exit 0 when the clean copy passes and every mutant is killed, else 1.
A surviving mutant means a rule could be broken without any test noticing (a false pass).
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COPY = ('probe.py', 'qualify.py', 'idle_ab.py', 'static58v79.py', 'lib', 'tests')
CLASSES = ('ProbeTests', 'DtTests', 'QualifyTests', 'IdleTests')

# (name, file, original text, weakened text). The original must occur exactly once.
MUTANTS = [
    ('provider-by-label', 'probe.py',
     "if rec['enabled'] and rec['node'] not in provider_nodes:",
     "if rec['enabled'] and label not in providers:"),
    ('driver-lost-as-risk', 'probe.py',
     "add('driver-lost', 'regression'", "add('driver-lost', 'risk'"),
    ('missing-devices-ignored', 'probe.py',
     "left_b = [k for k in bdevs if k not in ndevs]", "left_b = []"),
    ('ambiguous-address-pairs', 'probe.py',
     "if a and len(ib.get(a, ())) == 1 and len(i_n.get(a, ())) == 1:", "if a and i_n.get(a):"),
    ('smc-by-index', 'probe.py',
     "key = SMC_LABELS.get(label)",
     "key = ('system_mW', 'heatpipe_mW', 'ac_input_mW', 'rail_3v8_mW')[int(f[5]) - 1]"),
    ('drift-uptime-off', 'probe.py',
     "elif x + y > uptime * 1000 * 1.02 + 2000:", "elif False:"),
    ('drift-falling-off', 'probe.py',
     "if isinstance(x, int) and isinstance(y, int) and y < x:", "if False:"),
    ('settle-guard-off', 'probe.py',
     "if settled and base_settled and ns == 'active':", "if ns == 'active':"),
    ('debugfs-allowed', 'probe.py',
     "if rel.startswith('sys/kernel/debug') or rel.startswith('sys/power'):", "if False:"),
    ('mac-redaction-off', 'probe.py',
     "    if MAC_LIKE.search(name):", "    if False:"),
    ('die-plausibility-off', 'probe.py',
     "elif not (5000 <= die <= 130000):", "elif False:"),
    ('class-count-as-risk', 'probe.py',
     "add('class-count-fell', 'regression', c,", "add('class-count-fell', 'risk', c,"),
    ('runtime-error-off', 'probe.py',
     "if rec.get('runtime_status') == 'error':", "if False:"),
    ('aba-false-positive-off', 'qualify.py',
     "if ac is not None and key in ac:", "if False:"),
    ('58-after-ignored', 'qualify.py',
     "elif key in cb:", "elif True:"),
    ('keep-live-flag-ignored', 'qualify.py',
     "elif set(darts_b) <= kl_b and not kl_a & set(USB_DARTS):", "elif darts_b:"),
    ('idle-margin-ignored', 'idle_ab.py',
     "elif lo > margin:", "elif lo > 0:"),
    ('idle-drift-off', 'idle_ab.py',
     "if drift and abs(drift['diff']) > margin:", "if False:"),
    ('idle-thermal-off', 'idle_ab.py',
     "abs(db['mean'] - da['mean']) > 4000:", "abs(db['mean'] - da['mean']) > 4000000:"),
    ('idle-no-blocks', 'idle_ab.py',
     "per = max(1, int(round(block_s / step)))", "per = 1"),
    ('idle-device-regression-off', 'idle_ab.py',
     "if any(d['class'] == 'regression' for d in devices) and code == 0:", "if False:"),
    ('idle-min-valid-off', 'idle_ab.py',
     "if s['valid'] < MIN_VALID or", "if s['valid'] < 0 or"),
    ('idle-busy-gate-off', 'idle_ab.py',
     "        if frac > MAX_BUSY:", "        if False:"),
    ('idle-charging-gate-off', 'idle_ab.py',
     "if cur['battery_status'] not in ('Full', 'Not charging'):", "if False:"),
    ('dt-phandles-unresolved', 'lib/dtcompare.py',
     "    vals = cells(val)\n    out, i = [], 0\n    while i < len(vals):\n        target = ph.get(vals[i])\n"
     "        i += 1\n        if target is None:\n            out.append(f'?{vals[i-1]}')\n            continue\n"
     "        n = 0\n",
     "    vals = cells(val)\n    out, i = [], 0\n    while i < len(vals):\n        target = None\n"
     "        i += 1\n        if target is None:\n            out.append(f'?{vals[i-1]}')\n            continue\n"
     "        n = 0\n"),
    ('dt-driver-lookup-empty', 'static58v79.py',
     "return sorted({mod for pat, mod in pats if fnmatch.fnmatchcase(modalias, pat)}), compats",
     "return [], compats"),
    ('qualify-dpin-empty-confirmed', 'qualify.py',
     "    if not dpin:   # an empty list", "    if False:   # an empty list"),
    ('probe-internal-error-exit1', 'probe.py',
     "    except Exception as exc:  # an uncaught error", "    except ZeroDivisionError as exc:  # an uncaught error"),
]


def run_copy(work, mutant=None):
    os.makedirs(work)
    for name in COPY:
        src = os.path.join(HERE, name)
        dst = os.path.join(work, name)
        if os.path.isdir(src):
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns('__pycache__', 'mutate.py'))
        else:
            shutil.copyfile(src, dst)
    if mutant:
        _, rel, old, new = mutant
        path = os.path.join(work, rel)
        with open(path) as fh:
            text = fh.read()
        if text.count(old) != 1:
            return 'stale', f'pattern occurs {text.count(old)} times'
        with open(path, 'w') as fh:
            fh.write(text.replace(old, new))
    try:
        p = subprocess.run([sys.executable, '-IB', '-W', 'ignore', os.path.join(work, 'tests/test_power.py'),
                            *CLASSES], capture_output=True, text=True, timeout=180, cwd=work)
    except subprocess.TimeoutExpired:
        return 'killed', 'timeout'
    last = (p.stderr.strip().splitlines() or [''])[-1]
    if any(e in p.stderr for e in ('ModuleNotFoundError', 'ImportError', 'SyntaxError', 'IndentationError')):
        return 'invalid', 'mutant does not load: ' + last   # not a kill by a rule test
    return ('passed' if p.returncode == 0 else 'killed'), last


def main(argv):
    sel = argv[argv.index('-k') + 1] if '-k' in argv else ''
    os.makedirs(os.path.join(HERE, 'scratch'), exist_ok=True)
    top = tempfile.mkdtemp(prefix='mut-', dir=os.path.join(HERE, 'scratch'))
    ok = True
    try:
        state, last = run_copy(os.path.join(top, 'clean'))
        print(f'clean copy: {state} ({last})', flush=True)
        if state != 'passed':
            return 1
        for i, m in enumerate(x for x in MUTANTS if sel in x[0]):
            state, last = run_copy(os.path.join(top, f'm{i}'), m)
            good = state == 'killed'
            ok &= good
            tag = {'killed': 'killed  ', 'passed': 'SURVIVED', 'stale': 'STALE   ', 'invalid': 'INVALID '}[state]
            print(f'{tag} {m[0]:30} {last}', flush=True)
    finally:
        shutil.rmtree(top, ignore_errors=True)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
