"""Offline check of local receipts. Original data and previous reports are read-only."""
import hashlib,json,math,os,re,statistics as st,subprocess as sp,sys,tempfile
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from gpu.fixture import accepted

ROOT=D/'runs'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def need(ok,msg):
    if not ok:raise ValueError(msg)
def read(p):
    return json.loads(p.read_bytes())
def rows(p):
    return list(map(json.loads,p.read_bytes().splitlines()))
def individual(p):
    events=rows(p/'events.jsonl')
    first,last=events[0],events[-1]
    final_event='unchanged' if p.name.startswith('default-') else 'restored'
    need(first['event']=='begin' and last['event']==final_event and first['original']==last['mode']
         and first.get('level',0)==last.get('level',0),'restoration '+p.name)
    end=read(p/'complete')
    need(all(end[k]==first['service'][k] for k in ('NRestarts','MainPID')),'restarted service')
    kinds=[k['event'] for k in events]
    replay={'compiler':'compiler/measure.py','matched':'match.py','egl':'graphics.py','mixed':'mixed.py',
            'encode':'placement.py','clip':'clip.py','product':'matrix/study.py',
            'quality':'x264/qualify.py','cycle':'default.py','bandwidth':'bandwidth.py',
            'transfer':'transfer.py','foreground':'foreground.py','arrays':'arrays/measure.py',
            'array_sweep':'arrays/sizes.py','ceiling':'levels.py','timing':'cadence/compare.py',
            'spaced':'development.py','gated':'gated.py'}
    program=next((v for k,v in replay.items() if k in kinds),'report.py')
    details=[q for q in events if ('metrics' in q or q['event'] in ('peak','quality')) and q['event']!='warm']
    need(details and all('job' in q or 'jobs' in q for q in details),'missing observations')
    jobs=sum(len(q['jobs']) if 'jobs' in q else 1 for q in details)
    name='report.json'
    with tempfile.TemporaryDirectory(prefix='replay-') as tmp:
        f=Path(tmp)/p.name
        f.mkdir()
        for path in ('complete','data.jsonl','events.jsonl'):(f/path).symlink_to(p/path)
        params=[] if program=='report.py' else ['--report']
        sp.run(['/usr/bin/python3','-I','-B',D/program,*params,f],check=True,
               stdin=sp.DEVNULL,stdout=sp.DEVNULL,timeout=50)
        replayed=read(f/name)
        old=read(p/name)
        # The original report schema predates the extra single-thread level.
        if (program=='report.py' and 'initial_single_mhz' not in old and
            replayed.get('initial_single_mhz')==first.get('level',0)==0):
            del replayed['initial_single_mhz']
        need(replayed==old,'changed report '+p.name)
    return dict(reader=program,observations=len(details),timed_jobs=jobs,profile=first['original'],
                single_mhz=first.get('level',0),summary_sha256=sha(p/name))
def desktop(p):
    import desk_report
    result=desk_report.compute(p)
    need(result==read(p/'summary.json'),'changed desktop trace '+p.name)
    return dict(reader='desk_report.py',segments=len(result['order']),summary_sha256=sha(p/'summary.json'))
def gpu_trials():
    d=ROOT/'dense-trained-z0w1_smq'
    p=ROOT/'pack-trained-i7ffj_ga'
    screen={}
    trained={}
    for folder,kind in [(d,'dense'),(p,'pack')]:
        lib=D/kind/('eye_'+kind+'.so')
        tests=ROOT/('dense-screen-pqe0euk8' if kind=='dense' else 'pack-screen-q_a511e5')
        for src in [folder,tests]:
            rec=read(src/'complete')
            need(rec['dll']==sha(lib) and rec['peak_C']<80,'GPU receipt mismatch')
        got=rows(tests/'cases.jsonl')
        need(got==read(tests/'report.json') and all(not x['mismatch']for x in got),'layer check')
        screen[kind]=dict(cases=len(got),summary_sha256=sha(tests/'report.json'))
        if kind=='pack':
            screen[kind]['compared']=sum(x['compared'] for x in got)
            need(screen[kind]['compared']==74711040,'pack count')
    alternate=read(p/'report.json')
    for a in read(d/'report.json'):
        n=a['batch']
        b=alternate[str(n)]
        need(len(a['logits'])==64 and a['logits']==b['logits'] and a['output']==b['output']
             and all(len(bytes.fromhex(x))==32 for x in a['logits']),'score mismatch')
        need(''.join(x['code'] for x in a['results'])=='ABBA' and len(b['results'])==3,'GPU order')
        for result in a['results']+b['results']:
            accepted(result)
            need(result['batch']==n and result['output_sha256']==a['output'] and
                 result['prompt_tokens']==128 and result['tokens_per_lane']==64,'GPU output')
        rates={c:st.median(x['decode_aggregate_tps'] for x in a['results'] if x['code']==c)for c in 'AB'}
        need(rates==a['median'] and math.isclose(a['speedup'],rates['B']/rates['A']),'throughput mismatch')
        rates['repacked']=st.median(x['decode_aggregate_tps']for x in b['results'])
        trained[str(n)]=dict(per_step_scores=248320*n,tokens=64,rates=rates)
    need(set(trained)=={'1','4'},'unexpected workload')
    return dict(screen=screen,trained=trained,summary_sha256=[sha(f/'report.json')for f in (d,p)])
def audit():
    result={}
    excluded=[]
    for p in sorted(ROOT.iterdir()):
        if not p.is_dir() or p.is_symlink():continue
        if (p/'summary.json').is_file() and (p/'data.jsonl').is_file():
            result[p.name]=desktop(p)
        elif (p/'events.jsonl').is_file():
            if not (p/'complete').exists() or not (p/'report.json').exists():
                excluded.append(p.name)
            else:result[p.name]=individual(p)
    gpu=gpu_trials()
    jobs=sum(item.get('timed_jobs',0) for item in result.values())
    entries=sum(item.get('observations',0)for item in result.values())
    windows=sum(item.get('segments',0)for item in result.values())
    return dict(verified=result,sessions=len(result),timed_jobs=jobs,observations=entries,desktop_windows=windows,
                omitted_without_complete_report=excluded,gpu=gpu)
if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:] not in ([],['--save']):raise SystemExit('Run without options to verify the receipts.')
    out=audit()
    if sys.argv[1:]:
        with tempfile.NamedTemporaryFile('w',dir=ROOT,delete=False)as tmp:
            print(json.dumps(out,allow_nan=False,indent=2),file=tmp)
        os.replace(tmp.name,ROOT/'audit.json')
    print('Verified',out['sessions'],'sessions,',out['timed_jobs'],'timed jobs,',out['desktop_windows'],
          'desktop windows, and both GPU alternatives.')
    print('No complete measurement report, left out:',', '.join(out['omitted_without_complete_report']))
