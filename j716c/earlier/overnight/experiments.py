"""Small isolated user-space experiments, measured under the unchanged match guards."""
from pathlib import Path
import sys, os, signal, re, json, hashlib, statistics as st
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import guard as g
from guard import need
import linux, series, visit, windows, pace_report
LOG=g.LOG
RAW=g.RAW
ORDER='ABBABAAB'
def digest(f):
    with Path(f).open('rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
def save(folder,data):
    with (folder/'analysis.json').open('x') as f:
        f.write(json.dumps(data,indent=2,allow_nan=False)+'\n')
def panel(folder):
    data=windows.read(folder/'samples.jsonl')
    need(data and all(r['ac']==1 and r['brightness']==.4 and r['actual_brightness']==g.ACTUAL/600 for r in data),'changed display/AC, reject')
    return dict(samples=len(data),peak=max(r['TCMb'] for r in data),max_fan=max(max(r['F0Ac'],r['F1Ac']) for r in data))
def vector(s,variant,chains=0):
    builds={'A':LOG/'pace/reference/pace','B':LOG/'pace'/variant/'pace'}
    need(digest(builds['A'])==digest(series.BIN/'pace'),'reference mismatch')
    s.mark('variants',variants={k:digest(p) for k,p in builds.items()},source=digest(g.MATCH/'pace.c'),variant=variant)
    for i,mode in enumerate(ORDER,1):
        s.cool(threshold=60,minimum=6)
        name=f'{mode}-{i}'
        s.job(name,[builds[mode],'8','1','default',str(chains)],tail=6,timeout=16)
        h,_,f=pace_report.validate(windows.read(s.root/(name+'.out')))
        need(h['chains']==chains and h['workers']==1 and h['policy']=='default','wrong load')
        print('blocks/s',round(f['blocks']*1e9/f['elapsed_ns']),'p99',f['response_us'][2],flush=True)
def vector_read(folder):
    jobs=windows.report(folder)
    need(list(jobs)==[f'{k}-{i}' for i,k in enumerate(ORDER,1)],'job order')
    rows=[]
    for name,cost in jobs.items():
        h,_,f=pace_report.validate(windows.read(folder/(name+'.out')))
        rows.append(dict(name=name,rate=f['blocks']*1e9/f['elapsed_ns'],p99=f['response_us'][2],
                    wake99=f['wakeup_us'][2],lost=f['skipped']+f['miss'],J=cost['system_J'],
                    mJ_per_block=cost['system_J']/f['blocks']*1000,peak=cost['peak_C'],start=cost['start_C']))
    out={'rows':rows,'conditions':panel(folder)}
    for k in 'AB':
        out[k]={x:st.median(r[x] for r in rows if r['name'][0]==k) for x in rows[0] if x!='name'}
        print(k,out[k])
    save(folder,out)
def choose(plan,label,variant):
    linux.qualify()
    with linux.exclusive():
        if plan in ('vector','vector-mixed'):
            need(variant in ('ordered','unrolled','localordered','o2','tile'),'unknown build')
            linux.PLANS[plan]=lambda s:vector(s,variant,4 if plan=='vector-mixed' else 0)
            dest=linux.run(plan,label+'-'+plan,limit_min=8,cooldown=120)
            vector_read(dest)
        else:
            need(plan in linux.PLANS,'unsupported experiment')
            if plan=='encoding' and variant in ('nv12','nv12-1','nv12-2','nv12-4'):
                import media
                media.install(int(variant.partition('-')[2] or 0))
                print('Apple AVE',variant,'in this process only.',flush=True)
            elif variant!='stock':
                ordinary=plan in ('priorities','fixed','calibrate','cpu','gpu','mixed') and variant in ('ordered','unrolled','tile')
                grouped=plan in ('gpu','mixed') and variant in ('group','recorded')
                need(ordinary or grouped,'bad variant')
                if grouped:
                    import subprocess
                    subprocess.run(['sha256sum','--status','-c',LOG/'pace/groups.sha256'],check=True,timeout=4)
                series.BIN=LOG/'pace'/variant
                need((series.BIN/'pace').is_file(),'variant missing')
                if variant=='ordered':
                    # The earlier alternating controls recorded both binary identities and
                    # the source hash. Keep the larger serial trials on those exact bits.
                    rec,=[r for r in windows.read(RAW/'v1-vector/events.jsonl') if r['event']=='variants']
                    need(rec['variant']==variant and rec['source']==digest(g.MATCH/'pace.c') and
                         rec['variants']=={'A':digest(LOG/'pace/reference/pace'),'B':digest(series.BIN/'pace')},
                         'ordered build no longer matches the short control')
                print('Explicit build',variant,digest(series.BIN/'pace'),flush=True)
            visit.execute([(plan,label+'-'+plan,visit.LIMITS.get(plan,15))],visit.readout.REFERENCE)
            print(panel(RAW/(label+'-'+plan)))
def launch(plan,label,variant='stock'):
    need(re.fullmatch('[a-z0-9-]{1,40}',label) and re.fullmatch('[a-z0-9-]+',plan),'name')
    dest=RAW/(label+'-'+plan)
    need(not dest.exists(),'preserve existing results')
    with g.lock(),(LOG/(dest.name+'.trace')).open('x') as trace:
        g.run([sys.executable,'-I','-B',__file__,'_worker',plan,label,variant],trace)
if __name__=='__main__':
    def stop(*args):raise SystemExit(143)
    for sig in (signal.SIGTERM,signal.SIGHUP):signal.signal(sig,stop)
    os.umask(0o077)
    if sys.argv[1]=='_worker':choose(*sys.argv[2:])
    else:launch(*sys.argv[1:])
