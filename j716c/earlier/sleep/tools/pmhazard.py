#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Static scan for system-sleep hang hazards in kernel driver sources.

  pmhazard.py [--depth N] [--json] FILE_OR_DIR...

For every function reachable from a system-sleep entry point, report
waits that can block for good while the PM core holds tasks frozen:

  freezable-flush   flush_work()/flush_delayed_work() of a work item, or
                    flush/drain of a workqueue, that the same sources queue
                    on a freezable workqueue (system_freezable_wq,
                    system_freezable_power_efficient_wq, or a queue
                    allocated with WQ_FREEZABLE). Between freezing and
                    thawing such work never runs, so the flush never ends.
  unbounded-wait    wait_for_completion(), wait_event(), wait_on_bit() and
                    friends with no timeout.
  untimed-poll      read*_poll_timeout*() with a timeout of 0 (no bound).

Entry points: callbacks named in a dev_pm_ops initializer (.prepare,
.suspend, .suspend_late, .resume_early, .resume, .complete and the
SYSTEM_SLEEP/LATE/NOIRQ helper macros), plus PM notifier callbacks (any
function whose body names PM_SUSPEND_PREPARE or PM_POST_SUSPEND).

The call graph is built by name across all given files and is depth
limited, so it over-approximates (function pointers are not followed and
same-named static functions in different files merge). Every hit is a
lead to read, not a finding. Read-only; standard library only.
"""
import json
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fnx import _strip, definitions  # noqa: E402

PM_FIELDS = ('prepare', 'suspend', 'suspend_late', 'resume_early', 'resume',
             'complete', 'suspend_noirq', 'resume_noirq')
SYS_PHASES = {'prepare', 'suspend', 'resume', 'complete'}
MACROS = {
    'SYSTEM_SLEEP_PM_OPS': ('suspend', 'resume'),
    'SET_SYSTEM_SLEEP_PM_OPS': ('suspend', 'resume'),
    'LATE_SYSTEM_SLEEP_PM_OPS': ('suspend_late', 'resume_early'),
    'SET_LATE_SYSTEM_SLEEP_PM_OPS': ('suspend_late', 'resume_early'),
    'NOIRQ_SYSTEM_SLEEP_PM_OPS': ('suspend_noirq', 'resume_noirq'),
    'SET_NOIRQ_SYSTEM_SLEEP_PM_OPS': ('suspend_noirq', 'resume_noirq'),
}
FREEZABLE_WQ = {'system_freezable_wq', 'system_freezable_power_efficient_wq'}
UNBOUNDED = re.compile(
    r'\b(wait_for_completion|wait_for_completion_io|wait_for_completion_killable|'
    r'wait_for_completion_interruptible|wait_event|wait_event_killable|'
    r'wait_event_interruptible|wait_event_idle|wait_on_bit|wait_on_bit_io|'
    r'wait_var_event)\s*\(')
POLL = re.compile(r'\b(read[bwlq]?(?:_relaxed)?_poll_timeout(?:_atomic)?|'
                  r'readx_poll_timeout(?:_atomic)?|regmap_read_poll_timeout)\s*\(')
CALL = re.compile(r'\b([A-Za-z_]\w*)\s*\(')
KEYWORDS = {'if', 'for', 'while', 'switch', 'return', 'sizeof', 'defined',
            'typeof', '__typeof__', 'case', 'do'}


def _args(text, open_paren):
    """Split the argument list starting at text[open_paren] == '('."""
    depth, cur, out = 0, [], []
    for ch in text[open_paren:]:
        if ch == '(':
            depth += 1
            if depth == 1:
                continue
        elif ch == ')':
            depth -= 1
            if depth == 0:
                out.append(''.join(cur).strip())
                return out
        elif ch == ',' and depth == 1:
            out.append(''.join(cur).strip())
            cur = []
            continue
        cur.append(ch)
    return out


def _member(expr):
    """'&dcp->brightness.fade_work' -> 'brightness.fade_work'."""
    e = expr.replace(' ', '').lstrip('&')
    e = re.sub(r'^\(+|\)+$', '', e)
    parts = re.split(r'->', e)
    return parts[-1] if len(parts) > 1 else e


def collect(paths):
    files = []
    for p in paths:
        if os.path.isdir(p):
            for root, _, names in os.walk(p):
                for n in sorted(names):
                    if n.endswith(('.c', '.inc', '.h')) and not re.search(r'(_test|-test|kunit)', n):
                        files.append(os.path.join(root, n))
        else:
            files.append(p)
    return files


def scan(paths, depth=8):
    funcs = {}                    # name -> list of (file, line, clean body)
    roots = []                    # (name, phase, file)
    freezable_items, freezable_wqs = set(), set(FREEZABLE_WQ)
    queued_on = {}                # member -> set of wq names
    alloc_kinds = {}              # wq member name -> {'F', 'N'}
    for path in collect(paths):
        src = open(path, encoding='utf-8', errors='replace').read()
        clean = _strip(src)
        for m in re.finditer(r'(\w+)\s*=\s*alloc_(?:ordered_)?workqueue\s*\(', clean):
            a = _args(clean, clean.index('(', m.end() - 1))
            kind = 'F' if any('WQ_FREEZABLE' in x for x in a[1:2]) else 'N'
            alloc_kinds.setdefault(m.group(1), set()).add(kind)
        for m in re.finditer(r'\b(queue_work|queue_delayed_work|mod_delayed_work|'
                             r'queue_work_on|queue_delayed_work_on|mod_delayed_work_on)\s*\(', clean):
            a = _args(clean, m.end() - 1)
            if m.group(1).endswith('_on'):
                a = a[1:]
            if len(a) >= 2:
                wq = _member(a[0])
                queued_on.setdefault(_member(a[1]), set()).add(wq)
        for name, s, e in definitions(src):
            body = clean[s:e]
            line = src.count('\n', 0, s) + 1
            funcs.setdefault(name, []).append((path, line, body))
            if 'PM_SUSPEND_PREPARE' in body or 'PM_POST_SUSPEND' in body:
                roots.append((name, 'pm-notifier', path))
        for m in re.finditer(r'struct\s+dev_pm_ops\s+\w+\s*=\s*\{', clean):
            depth_b, k = 0, m.end() - 1
            while k < len(clean):
                if clean[k] == '{':
                    depth_b += 1
                elif clean[k] == '}':
                    depth_b -= 1
                    if depth_b == 0:
                        break
                k += 1
            init = clean[m.end():k]
            for f in PM_FIELDS:
                for mm in re.finditer(r'\.%s\s*=\s*(?:pm_sleep_ptr\s*\(\s*)?(\w+)' % f, init):
                    roots.append((mm.group(1), f, path))
            for mac, (a_ph, b_ph) in MACROS.items():
                for mm in re.finditer(r'\b%s\s*\(' % mac, init):
                    a = _args(init, mm.end() - 1)
                    if len(a) == 2:
                        for fn, ph in zip(a, (a_ph, b_ph)):
                            if fn not in ('NULL', '0'):
                                roots.append((fn, ph, path))
    ambiguous = set()
    for name, kinds in alloc_kinds.items():
        if 'F' in kinds:
            freezable_wqs.add(name)
            if 'N' in kinds:
                ambiguous.add(name)
    nonfreezable = {n for n, k in alloc_kinds.items() if k == {'N'}}
    for item, wqs in queued_on.items():
        if wqs & freezable_wqs:
            freezable_items.add(item)
            if (wqs - freezable_wqs) or (wqs & ambiguous):
                ambiguous.add(item)

    def hazards(body):
        out = []
        for m in re.finditer(r'\b(flush_work|flush_delayed_work)\s*\(', body):
            a = _args(body, m.end() - 1)
            if a and _member(a[0]) in freezable_items:
                it = _member(a[0])
                tag = 'freezable-flush?' if it in ambiguous else 'freezable-flush'
                out.append((tag, f'{m.group(1)}({a[0]}) queued on {"/".join(sorted(queued_on[it]))}'))
        for m in re.finditer(r'\b(flush_workqueue|drain_workqueue)\s*\(', body):
            a = _args(body, m.end() - 1)
            if a and _member(a[0]) in freezable_wqs:
                w = _member(a[0])
                tag = 'freezable-flush?' if w in ambiguous else 'freezable-flush'
                out.append((tag, f'{m.group(1)}({a[0]})'))
        for m in UNBOUNDED.finditer(body):
            a = _args(body, m.end() - 1)
            out.append(('unbounded-wait', f'{m.group(1)}({", ".join(a)[:60]})'))
        for m in POLL.finditer(body):
            a = _args(body, m.end() - 1)
            if a and a[-1].strip() in ('0', '0U', '0UL'):
                out.append(('untimed-poll', f'{m.group(1)}(..., {a[-1]})'))
        return out

    results = []
    for root, phase, rpath in sorted(set(roots)):
        if root not in funcs:
            continue
        seen, frontier = {root: [root]}, [root]
        for _ in range(depth):
            nxt = []
            for fn in frontier:
                for _, _, body in funcs.get(fn, []):
                    for c in CALL.findall(body):
                        if c in KEYWORDS or c in seen or c not in funcs:
                            continue
                        seen[c] = seen[fn] + [c]
                        nxt.append(c)
            frontier = nxt
        for fn, chain in seen.items():
            for path, line, body in funcs[fn]:
                for kind, what in hazards(body):
                    results.append({'root': root, 'phase': phase, 'root_file': rpath,
                                    'kind': kind, 'what': what, 'function': fn,
                                    'file': path, 'line': line, 'chain': chain})
    return results, sorted(freezable_items), sorted(freezable_wqs), sorted(ambiguous)


def main(argv):
    depth, as_json, paths = 8, False, []
    it = iter(argv[1:])
    try:
        for a in it:
            if a in ('-h', '--help'):
                print(__doc__)
                return 0
            if a == '--depth':
                depth = int(next(it))
                if depth < 0:
                    raise ValueError(depth)
            elif a == '--json':
                as_json = True
            elif a.startswith('-'):
                raise ValueError(a)
            else:
                paths.append(a)
    except (StopIteration, ValueError) as e:
        print(f'pmhazard: bad arguments ({str(e) or "--depth needs a value"})\n{__doc__}',
              file=sys.stderr)
        return 2
    if not paths:
        print(__doc__, file=sys.stderr)
        return 2
    missing = [x for x in paths if not os.path.exists(x)]
    if missing:
        print(f'pmhazard: no such file or directory: {", ".join(missing)}', file=sys.stderr)
        return 2
    results, items, wqs, amb = scan(paths, depth)
    if as_json:
        json.dump({'freezable_items': items, 'freezable_wqs': wqs, 'ambiguous': amb,
                   'hits': results},
                  sys.stdout, indent=1)
        print()
        return 0
    print(f'# freezable work items: {", ".join(items) or "-"}')
    print(f'# freezable workqueues: {", ".join(wqs)}')
    print(f'# ambiguous names (also non-freezable; hits marked ?): {", ".join(amb) or "-"}')
    order = {'freezable-flush': 0, 'freezable-flush?': 1, 'untimed-poll': 2, 'unbounded-wait': 3}
    for r in sorted(results, key=lambda r: (order[r['kind']], r['root_file'], r['root'], r['line'])):
        print(f"{r['kind']:16} {r['phase']:12} {r['root']} -> {' > '.join(r['chain'][1:]) or '(self)'}"
              f" : {r['what']}  [{r['file']}:{r['line']}]")
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
