"""Everyday tasks started from an idle machine, on a fixed schedule. Reads sensors, changes nothing."""
import json, os, statistics as st, subprocess as sp, sys, threading, time
from pathlib import Path
H=Path(__file__).resolve().parent; W=H/'work'
HW=next(p for p in Path('/sys/class/hwmon').glob('hwmon*') if (p/'name').read_text().strip()=='macsmc_hwmon')
def chan(kind,label):
    p=next(p for p in HW.glob(kind+'*_label') if p.read_text().strip()==label)
    return p.with_name(p.name.replace('_label','_input'))
PWR,HOT=chan('power','Total System Power'),chan('temp','TCMb')
POL=[Path(f'/sys/devices/system/cpu/cpufreq/policy{i}') for i in (0,6,12)]
SRC=W/'unit.c'
if not SRC.exists():
    body='\n'.join(f'''static double f{i}(double *a,int n){{double s=0;for(int j=1;j<n;j++){{s+=a[j]*a[j-1]+{i}.5;a[j]=sin(s)*{i}+cos(a[j]);}}return s;}}''' for i in range(160))
    SRC.write_text('#include <math.h>\n'+body+'\ndouble run(double*a,int n){double s=0;'+''.join(f's+=f{i}(a,n);' for i in range(160))+'return s;}\n')
PAGE=W/'page.html'
if not PAGE.exists():
    PAGE.write_text('''<!doctype html><title>t</title><div id=r></div><script>
let h='';for(let i=0;i<4000;i++)h+='<p style="padding:'+(i%7)+'px">row '+i+' <b>x'+(i*7919%1000)+'</b></p>';
r.innerHTML=h;let a=[];for(let i=0;i<300000;i++)a.push((i*2654435761)%4294967296);a.sort((x,y)=>x-y);
document.title='done '+r.offsetHeight+' '+a[77];</script>''')
TASKS={
 'shell':['bash','-lic','true'],
 'python':['python3','-c','import json,asyncio,sqlite3,email,http.client,decimal,xml.dom.minidom'],
 'node':['node','-e','let m={};for(let i=0;i<4e5;i++)m["k"+i%5000]=(m["k"+i%5000]||0)+i;JSON.parse(JSON.stringify(m))'],
 'editor':['nvim','--headless','+qa'],
 'compile':['gcc','-O2','-c',str(SRC),'-o',str(W/'unit.o')],
 'browser':['chromium','--headless=new','--disable-gpu','--no-first-run',f'--user-data-dir={W}/profile','--dump-dom','file://'+str(PAGE)],
}
def main(label,rounds,slot=2.2):
    samples=[];stop=threading.Event()
    def sample():
        while not stop.is_set():
            samples.append((time.monotonic(),int(PWR.read_text())/1e6,int(HOT.read_text())/1000,max(int((p/'scaling_cur_freq').read_text())//1000 for p in POL)))
            stop.wait(.1)
    env={**os.environ,'TMPDIR':str(W)}
    for n in TASKS: sp.run(TASKS[n],stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,env=env,timeout=60)
    sys.path.insert(0,str(H)); from quiet import settle
    before=settle(); threading.Thread(target=sample,daemon=True).start()
    out={n:[] for n in TASKS}; t0=time.monotonic()+1; k=0
    for r in range(rounds):
        for n,c in TASKS.items():
            time.sleep(max(0,t0+k*slot-time.monotonic())); k+=1
            a=time.perf_counter(); p=sp.Popen(c,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,env=env)
            # wait() with a timeout polls on a 50 ms back-off and rounds every result. Block instead.
            guard=threading.Timer(30,p.kill); guard.start(); p.wait(); out[n].append((time.perf_counter()-a)*1e3); guard.cancel()
            if p.returncode: raise SystemExit(f'{n} failed {p.returncode}')
    end=t0+k*slot+3; time.sleep(max(0,end-time.monotonic())); stop.set()
    s=[x for x in samples if t0<=x[0]<=end]
    J=sum((b[0]-a[0])*(a[1]+b[1])/2 for a,b in zip(s,s[1:]))
    rec=dict(label=label,quiet=before,at=time.time(),rounds=rounds,ms=out,J=J,seconds=s[-1][0]-s[0][0],peak_C=max(x[2] for x in s),start_C=s[0][2],top_MHz=max(x[3] for x in s))
    with open(H/'runs/burst.jsonl','a') as f: f.write(json.dumps(rec)+'\n')
    print(label,' '.join(f'{n}={st.median(v):.0f}' for n,v in out.items()),f"| {J/rec['seconds']:.2f} W mean, peak {rec['peak_C']:.1f} C, top {rec['top_MHz']} MHz, others {before[0]} cores{'' if before[2] else ' NOT QUIET'}")
main(sys.argv[1],int(sys.argv[2]))
