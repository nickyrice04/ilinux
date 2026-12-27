"""Time independent native build targets, verifying every linked binary across both schedules."""
from pathlib import Path
import subprocess as sp, hashlib, tempfile, importlib.util, sys, os, json, time, statistics
from concurrent.futures import ThreadPoolExecutor
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import guard as g
from guard import need
import windows
SOURCE=g.MATCH/'battery/compile.py'
spec=importlib.util.spec_from_file_location('cycle',SOURCE)
cycle=importlib.util.module_from_spec(spec)
spec.loader.exec_module(cycle)
order='ABBABAAB'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def build(count):
    temp=cycle.BENCH.parent/'build/match/tmp'
    need(count in (1,4) and os.geteuid()>0 and temp.is_dir() and not temp.is_symlink(),'bad build request')
    env=dict(os.environ,TMPDIR=str(temp),CLANG_MODULE_CACHE_PATH=str(temp.parent/'clang-cache'))
    sources={p.name:sha(p) for p in cycle.SOURCES}
    need(set(sources)=={'cpubench.c','membench.c','storbench.c','layout.c'},'changed sources')
    with tempfile.TemporaryDirectory(dir=temp) as name:
        root=Path(name)
        def compile_one(src):
            target=root/src.stem
            a=cycle.now()
            sp.run(['cc','-O3','-mcpu=native','-pthread',src,'-o',target],
                    cwd=root,env=env,check=True,timeout=6)
            need(os.access(target,os.X_OK),'build failed')
            return cycle.now()-a
        start=cycle.now()
        if count==1:
            laps=list(map(compile_one,cycle.SOURCES))
        else:
            with ThreadPoolExecutor(max_workers=count) as pool:
                laps=list(pool.map(compile_one,cycle.SOURCES))
        test=cycle.now()
        out=sp.check_output([root/'membench','stream','-t','1','-m','8','-r','3'],cwd=root,env=env,timeout=2)
        end=cycle.now()
        rows=[json.loads(r) for r in out.splitlines()]
        need([r['test'] for r in rows]==cycle.TESTS and all(r['threads']==1 and
             r['array_MiB']==8 and r['reps']==2 and 0<r['worst']<=r['median']<=r['best'] for r in rows),
             'build check drift')
        files={p.stem:sha(root/p.stem) for p in cycle.SOURCES}
        print(json.dumps(dict(workers=count,sources=sources,files=files,checks=cycle.TESTS,
                        start=start,test=test,end=end,laps=laps)))
def read(folder,jobs):
    need(list(jobs)==[f'{m}-{i}' for i,m in enumerate(order)],'order')
    ref=None
    result=[]
    for i,(key,stats) in enumerate(jobs.items()):
        r,=windows.read(folder/(key+'.out'))
        control=(r['sources'],r['files'],r['checks'])
        if ref is None:ref=control
        need(ref==control and r['sources']=={p.name:sha(p) for p in cycle.SOURCES} and
             r['workers']==(1 if order[i]=='A' else 4) and r['checks']==cycle.TESTS and
             r['start']<r['test']<r['end'] and len(r['laps'])==4 and
             all(0<x<6e9 for x in r['laps']),'incomplete build or different outputs')
        need(stats['tail_s']==6 and stats['seconds']>(r['end']-r['start'])/1e9,'window')
        result.append(dict(key=key,ms=(r['end']-r['start'])/1e6,cost=stats['system_J'],
                      compile_ms=(r['test']-r['start'])/1e6,peak=stats['peak_C']))
    return dict(rows=result,inputs=ref[0],binaries=ref[1],checks=ref[2],
                medians={mode:{k:statistics.median(r[k] for r in result if r['key'][0]==mode)
                        for k in ('ms','cost','compile_ms','peak')} for mode in 'AB'})
def compare(s):
    control=None
    for i,mode in enumerate(order):
        s.cool(threshold=61,minimum=5)
        key=f'{mode}-{i}'
        s.job(key,[sys.executable,'-I','-B',__file__,'1' if mode=='A' else '4'],tail=6,timeout=32)
        rows,=windows.read(s.root/(key+'.out'))
        if control is None:control=rows['files']
        need(rows['files']==control,'different linked output')
    return dict(order=order)
def replay(folder):
    r=json.loads((folder/'analysis.json').read_bytes())
    jobs=windows.report(folder)
    need(r['jobs']==jobs and r['order']==order,'replay')
    result=read(folder,jobs)
    tmp=HERE/'results/development.tmp'
    with tmp.open('x') as f:json.dump(result,f,indent=2,allow_nan=False)
    tmp.replace(tmp.with_suffix('.json'))
    print(result['medians'])
if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]==['--replay']:replay(g.RAW/'e1-development')
    elif sys.argv[1:] in (['1'],['4']):build(int(sys.argv[1]))
    else:raise SystemExit('Use the lab for measurements or pass --replay.')
