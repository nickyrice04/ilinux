"""Recheck CPU evidence without changing power state or running workloads."""
import sys,re,json,ast,hashlib
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import analyze,lab,encode,compare,desktop,diagnostic,sensitivity,combined
from lab import need
from codec import ffmpeg
def verify():
    for p in D.rglob('*.py'):ast.parse(p.read_text(),filename=str(p))
    compare.payload()
    need(diagnostic.crosscheck()==json.loads((D/'diagnostic.json').read_text())['previous'],'original run')
    need(all(desktop.replay(k)==x for k,x in json.loads((D/'desktop.json').read_text()).items()),'desktop')
    for name in ('placement-jkslscnt','fixed-pnz9hhqe','pilot-eo09e3zt','sweep-bhgn5de7'):
        d=D/'runs'/name
        current=analyze.analyze(d)
        need(json.loads(json.dumps(current))==json.loads((d/'report.json').read_text()),'saved run '+name)
    for k,c in sensitivity.CASES.items():
        need(sensitivity.replay(k,*c)==json.loads((D/'sensitivity.json').read_text())[k],'sensitivity '+k)
    p=D/'runs/encode-ymc9n8fa'
    rows,m=analyze.records(p)
    need([x['mode']for x in rows]==encode.ORDER,'order')
    need(all(encode.evidence(m,x)==x['stats'] for x in rows),'codec energy verification')
    cfg=json.loads((D/'diagnostic.json').read_text())
    need(cfg['encode']=={k:analyze.medians([r['stats']for r in rows if r['mode']==k]) for k in set(encode.ORDER)},'medians')
    plots=json.loads((D/'runs/sweep-bhgn5de7/sensitivity.json').read_text())
    need(cfg['unchanged']==plots['native'] and cfg['fixed']==plots['fixed'],'native metrics')
    ffmpeg.verified_argv()
    need((Path.home()/'.local/bin/eyelinux-ffmpeg').resolve()==(D/'codec/ffmpeg.py'),'codec command missing')
    need((Path.home()/'.local/bin/eyelinux-balanced').resolve()==(D/'balanced.py'),'session command missing')
    combo=D/'runs/combined-xc27agu_'
    rows,m=analyze.records(combo)
    need(''.join(r['label']for r in rows)==combined.ORDER,'session trial order')
    need(all(combined.evidence(m,r)==r['stats']for r in rows),'session energy verification')
    saved=json.loads((combo/'report.json').read_text())
    paired=json.loads((combo/'paired.json').read_text())
    need(paired['output_hashes']==1 and paired['count']==12 and paired['peak_C']==max(v['C']for v in m),'trial evidence')
    for mode in combined.MODES.values():
        samples=[r['stats']for r in rows if r['mode']==mode]
        need(len(samples)==4 and analyze.medians(samples)==saved['medians'][mode],'combined medians')
    rows,m=analyze.records(D/'runs/xverify-htywqhck')
    need(len(rows)==6 and all(r['equal'] and r['base']['output']==r['private']['output'] for r in rows),'format checks')
    rows,m=analyze.records(D/'runs/xscreen-7asmfgkw')
    need(len(rows)==14 and len(set(x['job']['output']for x in rows))==1,'screen')
    rows,m=analyze.records(D/'runs/xholdout-84mlgmn0')
    need(''.join(r['label'] for r in rows)=='ABBABAAB','independent video controls')
    for r in rows:
        j=r['job']
        need(r['sha256']=='8416928d9ee5af6d60234c106f63b3b2858dd00b44aeb5f61fa92b21a6b62bea','video reference')
        need(r['stats']['job_J']==analyze.window(m,j['begin'],j['end']+4)['J'] and
             r['stats']['fixed_J']==analyze.window(m,j['begin'],j['begin']+12)['J'],'video energy')
    verified=0
    for name in ('pin-gqotr8_a','pin-ju28mrx2'):
        rows,m=analyze.records(D/'runs'/name)
        for r in rows:
            j=r['job']
            lab.validate(j['argv'],j['output'])
            need(j['output']['threads']==18 and j['output']['kernel']=='fma','placement job')
            verified+=1
    need(verified==12,'placement count')
    for p in D.rglob('*.md'):
        for name in re.findall(r'\]\(([^)]+)\)',p.read_text()):
            if name.startswith(('https://','http://','#')):continue
            dest=p.parent/name.split('#')[0]
            need(dest.exists(),'missing link in '+p.name+' to '+name)
    for name in ['matrix/check','matrix/batch.so','work']:
        need((D/name).is_file(),name+' missing')
    need(hashlib.sha256(lab.WORK.read_bytes()).hexdigest()=='f0798d72139ee0fe2e4538edf6a8be477a4f4348e1e6f78d8fb24954b656b8bf','arithmetic binary')
    need(hashlib.sha256(lab.BENCH.read_bytes()).hexdigest()=='4f91fc3b790eac0c4605a21aed11548989e5fcdcdfc39e9844621e41a2b38f65','original cpubench changed')
    print('Verified original benchmark, CPU reports, video hashes, installed codec, desktop samples, code syntax and local links.')
if __name__=='__main__':verify()
