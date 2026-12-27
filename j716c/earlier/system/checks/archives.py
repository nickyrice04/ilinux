"""Bounded, offline checks for individual CPU fixture receipts. Does not import the host runner."""
from pathlib import Path
import hashlib,json,math,re
CHECKS=Path(__file__).resolve().parent
SYSTEM=CHECKS.parent
ROOT=SYSTEM.parent.parent
class Invalid(ValueError):
    pass
def need(ok,why):
    if not ok:raise Invalid(why)
def read(p,cap=2<<20):
    need(p.is_relative_to(ROOT) and p.resolve()==p and p.is_file() and p.stat().st_size<=cap,'path or size '+p.name)
    with p.open('rb') as f:d=f.read(cap+1)
    need(0<len(d)<=cap,'size')
    return d
def sha(b):return hashlib.sha256(b).hexdigest()
def _pairs(pairs):
    d=dict(pairs)
    need(len(d)==len(pairs),'duplicate field')
    return d
def decode(b):
    def finite(x):
        f=float(x)
        need(math.isfinite(f),'nonfinite')
        return f
    return json.loads(b,object_pairs_hook=_pairs,parse_constant=finite,parse_float=finite)
def text(d):return json.dumps(d,sort_keys=True,indent=2,allow_nan=False)+'\n'
def inventory(dest,extension='.json'):
    paths=sorted(dest.glob('*'+extension))
    need(0<len(paths)<=300,'archive count')
    return {p.name:sha(read(p)) for p in paths}
def from_index(dest,index):
    need(0<len(index)<=300,'index')
    for name,h in sorted(index.items()):
        need(re.fullmatch(r'\d{8}-\d{6}-[a-z0-9-]+-[0-9a-f]{6}\.json',name),'filename')
        b=read(dest/name)
        need(sha(b)==h,'receipt changed '+name)
        d=decode(b)
        need(d['stamp']+'.json'==name,'stamp')
        yield d
def pins(d,overrides=None):
    """Map an obsolete input's exact old digest to a preserved file when needed."""
    overrides=overrides or {}
    pins=d['params']['inputs']
    need(1<=len(pins)<=141 and set(pins)==set(d['paths']) and 'program' in pins,'incomplete pin list')
    controls=d['controls']
    need({'summit/system/checks/fixture.py','summit/system/checks/fixture_guest.py',
          'summit/system/lab/guard.py','summit/system/lab/runner.py',
          'summit/system/lab/enter.py','summit/system/lab/guest.py'}<=controls.keys() and 7<=len(controls)<30,'controller')
    for p,h in list(controls.items())+[(d['paths'][k],v) for k,v in pins.items()]:
        need(p.startswith('summit/') and len(p)<=480 and '..' not in Path(p).parts,'path')
        f=overrides.get((p,h),ROOT/p)
        need(sha(read(f))==h,'changed source '+p+' '+h[:12])
def envelope(d,mem,*,tasks=32,refusal=False):
    label=d['params']['label']
    need(re.fullmatch(r'\d{8}-\d{6}-'+re.escape(label)+r'-[0-9a-f]{6}',d['stamp']),'label')
    run=d['run']
    need(len(run['jobs'])==1,'jobs')
    j=run['jobs'][0]
    i=j['inside']
    f=j['finished']
    u=f['usage']
    g=j['result']
    need(g['label']==label and g['tag']=='result' and i['tag']=='inside' and j['ready']['tag']=='ready'
         and f['tag']=='finished','handshake')
    need(d['valid'] is (not refusal) and g['ok'] is (not refusal) and ('error' in d)==refusal
         and ('error' in g)==refusal,'outcome')
    need(i['limits']=={'memory.max':mem<<20,'memory.high':(mem*3//4)<<20,'memory.swap.max':0,
                       'pids.max':tasks,'cpu.weight':30},'scope limits')
    need(u['memory.events'].get('high')==0 and u['memory.events'].get('oom_kill')==0 and
         u['pids.events'].get('max')==0 and not any(u[k].get(e,1) for k,e in
         [('memory.events','max'),('memory.events','oom')]) and
         not any(u['memory.events'].values()) and not any(u['pids.events'].values()),'scope event')
    need(0<u['memory.peak']<=mem<<20 and 0<u['pids.peak']<=tasks,'peaks')
    t=d['origin']
    rows=d['rows']
    start=run['start']
    end=run['observed_end']
    need(0<t<i['at']<=j['ready']['at']<=start<=f['at']<=end and 0<g['duration']<=18 and
         g['duration']<=f['at']-start+.01 and end-start<18.2 and f['at']-i['at']<28,'job time')
    need(2<=len(rows)<400 and t+rows[0]['t']<=i['at'] and t+rows[-1]['t']>=end+.80,'coverage')
    for n,r in enumerate(rows):
        need((not n or 0<r['t']-rows[n-1]['t']<.65) and 0<r['elapsed']<=.2,'poll time')
        need(r['ac']==1 and r['capacity']>=60 and 5000<r['bt']<41000 and
             min(r['soc'],r['die'])>5000 and max(r['soc'],r['die'])<(68000 if n else 52000) and
             not r['thermal_alert'] and r['fans']==[0,0] and not any(r['events'].values()) and
             -.6<=r['thermal_age']<=3 and r['ctl'] not in ('inhibited','fault','error','external control','telemetry unavailable')
             and max(r['caps']+[r['req']])<=3696000,'AC or thermal guard')
        need(r['mi']>=24576 and 0<=r['psi']<.5 and r['profile']==rows[0]['profile'] and r['profile'] in
             ('low-power','performance','balanced') and 1<=r['uw']<=(125000000 if n else 38000000)
             and 0<=r['in_uw']<=150000000 and abs(r['batt_uw'])<=10000000,'host settings')
    need(len(g['steps'])<=160 and (refusal or all(s['timeout'] is False and s['rc']>=0 for s in g['steps'])),'child')
    return dict(peak_bytes=u['memory.peak'],peak_mC=max(max(r['soc'],r['die']) for r in rows),
                tasks=u['pids.peak'],polls=len(rows),profile=rows[0]['profile'])
def ceilings(reports):
    return dict(guests=len(reports),max_temp_C=max(e['peak_mC'] for e in reports)/1000,
                max_peak_MiB=round(max(e['peak_bytes'] for e in reports)/2**20,2),
                max_tasks=max(e['tasks'] for e in reports),polls=sum(e['polls'] for e in reports),
                profiles=sorted(set(e['profile'] for e in reports)))
