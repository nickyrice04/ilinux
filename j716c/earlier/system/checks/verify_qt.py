"""Cross-check outputs, test names and two repeat captures of each build."""
from pathlib import Path
from hashlib import sha256
import json
import sys

ROOT=Path(__file__).resolve().parent
IN=ROOT/'evidence'
NAMES={
    'original':'030857-qt-base-a3a517', 'updated':'031535-qt-shortsuite-ab69d0',
    'extra':'031359-qt-short-abdd14','original1':'031613-qt-fixedbase-b07ff2',
    'updated1':'031635-qt-fixedshort-cd1f6d','original2':'031712-qt-fixedbase-575890',
    'updated2':'031733-qt-fixedshort-45e9ff'
}

def require(v,msg):
    if not v:raise ValueError(msg)

def check():
    docs={}
    results={}
    for k,d in NAMES.items():
        p=IN/('20261222-'+d)
        file=p/'receipt.json'
        require(file.stat().st_size<1024*1024 and file.resolve()==file,'oversized')
        a=json.loads(file.read_bytes())
        require(a['stamp']==p.name and a['check']=='qt' and a['valid'] is True,'receipt')
        require(len(a['run']['jobs'])==1,'wrong job count')
        j=a['run']['jobs'][0]
        r=j['result']
        u=j['finished']['usage']
        require(r['ok'] is True and r['seconds']<18 and all(st.get('code',0)==0 for st in r['steps']),'steps')
        require(not any(u['memory.events'].values()) and not any(u['pids.events'].values()),'resource')
        require(u['memory.peak']<1536<<20 and u['pids.peak']<64,'ceiling')
        require('0 failed, 0 skipped' in r['steps'][-1]['log'] and 'QWARN' not in r['steps'][-1]['log'],'Qt')
        require(all(q['ac']==1 and max(q['die'],q['soc'])<68000 for q in a['rows']),'temperature')
        if not k.startswith('original'):
            require(sha256((ROOT/'desktop.patch').read_bytes()).hexdigest()==a['inputs']['desktop.patch'],'diff')
        for img in p.glob('ui-*.png'):
            require(img.stat().st_size<=300000 and sha256(img.read_bytes()).hexdigest()==r['snapshots'][img.name],'image')
        results[k]=r
        docs[k]={'receipt':str(file.relative_to(ROOT)),'sha256':sha256(file.read_bytes()).hexdigest(),
                 'qt_tests':len(r['checks']),'peak_bytes':u['memory.peak'],'peak_tasks':u['pids.peak'],
                 'peak_c':max(max(q['soc'],q['die']) for q in a['rows'])/1000,'seconds':r['seconds']}
    reg=set(results['original']['checks'])
    require(reg==set(results['updated']['checks']) and len(reg)==15,'existing tests')
    require(set(results['extra']['checks'])-reg=={'corners','headroomNotice','headroomFields'},'new tests')
    require(results['extra']['tree']==results['updated']['tree'],'mismatched test sources')
    groups=[[results[arm+str(i)] for i in (1,2)] for arm in ('original','updated')]
    for x,y in groups:require(x['tree']==y['tree'],'different repeat')
    snaps=[r['snapshots'] for pair in groups for r in pair]
    names=set(snaps[0])
    require(len(names)==23 and all(set(s)==names for s in snaps),'names')
    changed={}
    for i,n in ((0,'original'),(2,'updated')):
        changed[n]=sorted(k for k in names if snaps[i][k]!=snaps[i+1][k])
    common=sorted(k for k in names if len({s[k] for s in snaps})==1)
    no_match=sorted(k for k in names if not ({s[k] for s in snaps[:2]}&{s[k] for s in snaps[2:]}))
    return {'proof':docs,'same_in_all':common,'varies_on_repeat':changed,
            'no_cross_match':no_match,'checks_total_unique':len(reg)+3,'release_authorized':False}
if __name__=='__main__':
    print(json.dumps(check(),indent=2,allow_nan=False))
