#!/usr/bin/env python3
"""show.py FILE...: medians and tails per load, idle against busy."""
import collections, json, sys
def pct(x, p): x = sorted(x); return x[min(len(x) - 1, int(p * len(x)))] if x else float('nan')
def take(rows):
    o = collections.defaultdict(list)
    for r in rows:
        if 'key' in r: o['key>shown'] += [k[2] for k in r['key']]; o['key>event'] += [k[0] for k in r['key']]; o['event>commit'] += [k[1] - k[0] for k in r['key']]; o['commit>shown'] += [k[2] - k[1] for k in r['key']]
        if 'scroll' in r: o['frame gap'] += r['scroll']
        for n in ('save', 'plain'):
            if n in r: o['save 4K+fsync' if n == 'save' else 'save 1M'] += [sum(k) for k in r[n]]
        if 'read' in r: o['read 16K'] += r['read']
        for n in ('launch', 'shell'):
            if r.get(n): o[n] += [r[n]]
        if r.get('fetch'): o['dns'] += [r['fetch'][0]] if r['fetch'][0] else []; o['http'] += [r['fetch'][2]] if r['fetch'][2] else []
        for n in ('page', 'update', 'gap'):
            if n in r: o['page load' if n == 'page' else 'page update' if n == 'update' else 'page frame gap'] += r[n] if isinstance(r[n], list) else [r[n]]
        if 'wait' in r and r['cmd'] in ('key', 'scroll'):
            for w in r['wait']: o[f'{w} runq ms/{r["cmd"]}'] += [r['wait'][w][1]]
    return o
def main():
    cells = collections.defaultdict(list)
    for f in sys.argv[1:]:
        for l in open(f):
            d = json.loads(l)
            if d['kind'] == 'cell': cells[d['policy'], d['load'], d['cell']].append(d)
    for (p, load, c), v in cells.items():
        if c == 'I': continue
        b = take([r for d in v for r in d['rows']]); i = take([r for d in cells.get((p, load, 'I'), []) for r in d['rows']])
        print(f"\n== {p} / {load}: psi cpu {[d['psi']['cpu']['some'] for d in v]} io {[d['psi']['io']['some'] for d in v]}  dirty {[d['dirty_mb'] for d in v]} wb {[d['writeback_mb'] for d in v]} MHz {[d['mhz'] for d in v]} hot {[d['hot'] for d in v]} disk MB/s w {[round(d['disk']['wr_mb']/d['secs']) for d in v]} r {[round(d['disk']['rd_mb']/d['secs']) for d in v]}")
        print(f"{'':20}{'n':>5} {'idle p50':>9}{'p95':>8}{'max':>8} |{'busy p50':>9}{'p95':>8}{'max':>8}")
        for k in b:
            x = i.get(k, []); late = f"  late>12.5ms idle {sum(g > 12.5 for g in x)}/{len(x)} busy {sum(g > 12.5 for g in b[k])}/{len(b[k])}" if 'gap' in k else ''
            print(f"{k:20}{len(b[k]):5} {pct(x,.5):9.2f}{pct(x,.95):8.2f}{pct(x,1):8.2f} |{pct(b[k],.5):9.2f}{pct(b[k],.95):8.2f}{pct(b[k],1):8.2f}{late}")
if __name__ == '__main__': main()
