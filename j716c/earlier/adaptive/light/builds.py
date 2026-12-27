"""Fixed source compilation and smoke check with the previously validated binaries."""
from pathlib import Path
import hashlib,json,statistics as st
D=Path(__file__).resolve().parents[2]
MAC=Path.home()/'eyelinux/benchmarks'
ENTRY=D/'overnight/development.py'
REF=D/'overnight/results/development.json'
OPTIONS={'serial':1,'parallel':4}
def verify():
    def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
    if not (digest(ENTRY)=='ee1b3f440cb72679e4a4f2e28ca09a426013c2ba87fe7158ca8c466646d3dfa6'
       and digest(MAC/'match/battery/compile.py')=='67bc64fa5c38cdf82980eea1cc4c1fb01a37dacd041c950da872050a84d03537'):
        raise ValueError('compiler driver changed')
    expected=json.loads(REF.read_bytes())
    for name,want in expected['inputs'].items():
        p=MAC/('match' if name=='layout.c' else 'src')/name
        if digest(p)!=want:raise ValueError('input changed')
    return expected
def command(kind):
    return ['/usr/bin/python3','-I','-B',str(ENTRY),str(OPTIONS[kind])]
def checked(jobs,kind):
    expected=verify()
    spans=[]
    for job in jobs:
        x=json.loads(job['value'])
        if not (job['argv']==command(kind) and x['workers']==OPTIONS[kind] and
                x['sources']==expected['inputs'] and x['files']==expected['binaries'] and
                x['checks']==expected['checks'] and x['start']<x['test']<x['end'] and
                len(x['laps'])==4 and all(0<v<6e9 for v in x['laps'])):raise ValueError('different build')
        spans.append((x['end']-x['start'])*1e-9)
    if len(spans)!=4 or not all(0<=r['begin']-q['end']<.15 for q,r in zip(jobs,jobs[1:])):
        raise ValueError('incomplete build set')
    return dict(first_build_s=spans[0],later_build_s=st.median(spans[1:]),total_build_s=sum(spans))
