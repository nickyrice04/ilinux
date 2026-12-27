"""Equal work in both orders using the reference workload and the existing AC meter."""
from pathlib import Path
import ctypes, json, os, re, sys, time, signal, statistics as st
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from experiments import ORDER, digest, save, panel, g, need, RAW, LOG, linux, windows
from measure import Session, interrupted
from prefix import report
BACKEND='libggml-vulkan.so.0'
PREFIX=linux.OUT/'prefix/llama-prefix'
libc=ctypes.CDLL(None)
libc.clock_getcpuclockid.argtypes=(ctypes.c_int,ctypes.POINTER(ctypes.c_int))
libc.clock_getcpuclockid.restype=ctypes.c_int

class Clocked(Session):
    expected_lib=None
    def wait_for(self,event,until):
        result=super().wait_for(event,until)
        if event=='ready' and self.expected_lib:
            # Validate only the library this child actually mapped, log its hash.
            exe=Path('/proc',str(self.child.pid),'maps')
            libs={Path(line.split(maxsplit=5)[5]).resolve() for line in exe.read_text().splitlines() if '/libggml-vulkan.so' in line}
            need(libs=={self.expected_lib.resolve()},'unexpected runtime Vulkan library')
        if event in ('start','end'):
            cpu=ctypes.c_int()
            need(libc.clock_getcpuclockid(self.child.pid,ctypes.byref(cpu))==0,'child clock')
            value=time.clock_gettime_ns(cpu.value)
            self.mark('cpu',name=self.name,phase=event,ns=value)
        return result

def setup(case):
    lib=Path(os.environ['LLAMA_LIB'])/BACKEND
    control=(PREFIX,lib)
    fast=LOG/'greedy/llama-prefix'
    variants={
        'greedy':(control,(fast,lib)),
        'sleep':((PREFIX,LOG/'vk/original'/BACKEND),(PREFIX,LOG/'vk/sleep'/BACKEND)),
        'combined':(control,(fast,LOG/'vk/sleep'/BACKEND)),
        'fence':((PREFIX,LOG/'vk/original'/BACKEND),(PREFIX,LOG/'vk/fence'/BACKEND)),
    }
    return dict(zip('AB',variants[case]))

def parse(file):
    with file.open() as f:r,j=report.read_run(f)
    need(r['backend']=='Vulkan' and r['mode']=='reuse' and r['groups']==8 and len(j)==1,'protocol or mode')
    m=report.metrics(j)
    return dict(ms=m['group_median_ms'],first=m['initial_first_token_median_ms'],
                follow=m['followup_first_token_median_ms'],decode=m['after_first_per_token_median_ms'],
                first_done=m['question_total_medians_ms'][0],max=m['group_max_ms'],
                ids=m['checked_ids'],groups=[v['duration_ns']/1e6 for v in j[0]['rows']])

def compare(rows):
    need([r['name'] for r in rows]==[f'{key}-{i}' for i,key in enumerate(ORDER,1)],'pair order')
    keys=['ms','first','first_done','follow','decode','max','J','peak','start','cpu']
    pairs=[tuple(sorted(rows[i:i+2],key=lambda r:r['name'])) for i in range(0,len(rows),2)]
    out={'jobs':rows,'ids':sum(r['ids'] for r in rows)}
    for k in 'AB':
        subset=[r for r in rows if r['name'].startswith(k)]
        times=[x for r in subset for x in r['groups']]
        out[k]={key:st.median(r[key] for r in subset) for key in keys}
        out[k].update(group_p99=windows.quantile(times,.99),group_n=len(times))
    out['differences']={k:[b[k]-a[k] for a,b in pairs] for k in keys}
    out['pct']={k:[100*(b[k]/a[k]-1) for a,b in pairs] for k in keys if k not in ('peak','start')}
    out['start_range']=max(r['start'] for r in rows)-min(r['start'] for r in rows)
    return out

def analyze(dest):
    windows_by_name=windows.report(dest)
    cpu={}
    for event in windows.read(dest/'events.jsonl'):
        if event['event']=='cpu':
            m=cpu.setdefault(event['name'],{})
            need(event['phase'] not in m,'duplicate CPU timestamp')
            m[event['phase']]=event['ns']
    records=[]
    for name,w in windows_by_name.items():
        result=parse(dest/(name+'.out'))
        span=(cpu[name]['end']-cpu[name]['start'])/8e6
        need(span>0 and w['tail_s']==6 and result['ids']==160,'incomplete job')
        records.append(dict(name=name,J=w['system_J']/8,peak=w['peak_C'],start=w['start_C'],cpu=span,**result))
    output=compare(records)
    output['conditions']=panel(dest)
    save(dest,output)
    for k in 'AB':print(k,{q:round(v,4) for q,v in output[k].items()},flush=True)
    print(output['ids'],'timed IDs, paired %',{k:[round(x,2) for x in output['pct'][k]] for k in ('ms','J','cpu')})

def run(case,label):
    variants=setup(case)
    fixture=linux.fixture_path()
    dest=RAW/(label+'-'+case)
    meter=[sys.executable,'-I','-B',g.MATCH/'linux_meter.py','--count','0','--interval-ms','250']
    before,_=linux.ready(cooldown=150)
    records={key:[digest(f) for f in v] for key,v in variants.items()}
    with interrupted(),Clocked(dest,meter,deadline=time.time()+900,interval_ms=250) as s:
        s.mark('env',**before)
        s.mark('plan',name=case,builds=records)
        s.wait(5)
        for i,k in enumerate(ORDER,1):
            exe,lib=variants[k]
            s.expected_lib=lib
            name=f'{k}-{i}'
            env={h:v for h,v in os.environ.items() if not h.startswith(('LLAMA_','GGML_','LD_'))}
            env.update(MESA_SHADER_CACHE_DISABLE='true',XDG_CACHE_HOME=str(dest/'cache'),TMPDIR=str(dest),
                       LD_LIBRARY_PATH=str(lib.parent)+':'+os.environ['LLAMA_LIB'])
            # Match the native prefix controller. The display-on desktop
            # can settle above 57 C while charging and receiving data.
            s.cool(threshold=62,minimum=10)
            s.job(name,[exe,fixture,'reuse','8','--gate'],gate=True,tail=6,timeout=65,env=env)
            print(name,parse(dest/(name+'.out'))['ms'],flush=True)
        s.wait(3)
        after=linux.qualify()
        s.mark('env',**after)
        need(before==after,'changed conditions')
    analyze(dest)
def launch(case,label):
    setup(case)
    need(re.fullmatch('[a-z0-9-]{1,32}',label) and not (RAW/(label+'-'+case)).exists(),'choose a fresh name')
    with g.lock(),(LOG/f'{label}-{case}.trace').open('x') as trace:
        g.run([sys.executable,'-I','-B',__file__,'_worker',case,label],trace)
if __name__=='__main__':
    os.umask(0o077)
    def stop(*args):raise SystemExit(143)
    for sig in (signal.SIGTERM,signal.SIGHUP):signal.signal(sig,stop)
    if sys.argv[1]=='_worker':
        with linux.exclusive():run(*sys.argv[2:])
    else:launch(*sys.argv[1:])
