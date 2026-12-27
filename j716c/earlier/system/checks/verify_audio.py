"""Replay the pinned lab receipts. No service access, clients, audio or hardware."""
from collections import Counter
from pathlib import Path
import json,hashlib,re,math

HERE=Path(__file__).resolve().parent
RUNS=HERE/'evidence'
START=('capture-base','capture-pin','native-base','native-pin','native-missing',
       'pulse-base','pulse-pin','pulse-hold','pulse-missing','pulse-start','pulse-rec')
CASES=(*START,*('pulse-api-'+x+'-'+m for x in ('plain','hold','rules','bridge','quiet')
                 for m in ('start','hot')),'pulse-api-bridge-hot','pulse-api-bridge-start')
def require(q,why):
    if not q:raise ValueError(why)

def read(path):
    require(path.is_file() and path.resolve()==path and path.stat().st_size<=1048576,'source')
    return path.read_bytes()
def hashfile(path):return hashlib.sha256(read(path)).hexdigest()
def records():
    out=[]
    for name,sha in json.loads(read(HERE/'graph-evidence.json')).items():
        require(re.fullmatch('20261222-03[0-9]{4}-graph-[a-z-]+-[a-f0-9]{6}',name),'name')
        b=read(RUNS/name/'receipt.json')
        require(hashlib.sha256(b).hexdigest()==sha,'changed evidence')
        doc=json.loads(b)
        require(name==doc['stamp'] and doc['check']=='graph','stamp')
        out.append(doc)
    return out

def details(case,x):
    require(x['versions']=={'pipewire':'libpipewire 1.6.11','wireplumber':'libwireplumber 0.5.18'}
            and x['ok'] is True and len(x['checks'])>=2 and all(a is True for a in x['checks'].values()),'guest')
    if case.startswith('capture-'):
        fixed=case=='capture-pin'
        require(x['feeder_to']==['sim.mic']==x['plain_from'] and x['plain_440_windows']>=10 and
                x['pinned_alive'] and x['pinned_from']==(['sim.mic'] if fixed else []),'source')
        require(x['pinned_440_windows']>=10 if fixed else x['pinned_440_windows']==0,'microphone')
        return [x['plain_440_windows'],x['pinned_440_windows']]
    if case=='pulse-rec':
        rs=x['recordings']
        require([r['label'] for r in rs]==['plain','pinned'] and
           all(r['alive'] and r['feeds']==['sim.mic'] and r['windows']>=10 for r in rs),'recordings')
        return [r['windows'] for r in rs]
    require(x['control_windows']>=5,'positive control')
    if not case.startswith('pulse-api-'):
        absent=case in ('native-missing','pulse-start','pulse-missing')
        held=case.startswith('native-') or case in ('pulse-hold','pulse-missing')
        require(x['held']==held and x['pulse']==case.startswith('pulse-') and
                x['hold_option']==(case in ('pulse-hold','pulse-missing')) and
                x['missing_at_start']==absent and x['frames']>=48000,'policy')
        require(x['alive_1'] and x['alive_2'] and x['alive_3'] and
                (absent or x['before']==['sim.usb']) and x['after']==['sim.usb'],'routing')
        require(x['absent_1']==x['absent_2']==([] if held else ['sim.speakers']),'removal')
        require(x['wrong_windows']==0 if held else x['wrong_windows']>=5,'speaker')
        return [x['wrong_windows'],x['relink_ms']]
    label,mode=case.split('-')[2:]
    missing=mode=='start'
    bridge=label in ('quiet','bridge')
    expect=([['sim.bridge']] if bridge else [])+[['sim.usb']]
    away=([['sim.bridge']] if bridge else [])+([[]] if label!='plain' else [['sim.speakers']])
    require(x['label']==label and x['missing']==missing and x['alive_1'] and x['alive_2']
            and (missing or x['before']==expect) and x['after']==expect and
            x['absent_1']==x['absent_2']==away and (not bridge or x['relay_up']),'API routes')
    require(all(x['default_speaker_'+key] for key in ('before','absent','returned')),'default')
    require(x['speaker_frames']>48000 and x['usb_frames']>16000 and x['usb_windows']>=6,'destination tone')
    require(x['wrong_windows']>=5 if label=='plain' else x['wrong_windows']==0,'crossed route')
    marks=x['marks_ms']
    require(0==marks['start']<=marks['open']<=marks['first']<=marks['steady'] and
            0<x['add_ms']<=x['ready_ms'],'time')
    for mark,tag in [('first','first_write_before_add'),('steady','progress_before_add')]:
        require((marks[mark]<x['add_ms'])==x[tag],'write order')
    if label=='quiet':
        require(set(x['idle'])==({'sim.bridge','sim.link'} if missing else {'sim.bridge','sim.link','sim.usb'})
                and set(x['idle'].values())=={'suspended'},'idle state')
    return dict(open_ms=marks['open'],first_ms=marks['first'],steady_ms=marks['steady'],add_ms=x['add_ms'],
                progressed=x['progress_before_add'],spkr_windows=x['wrong_windows'],
                target_windows=x['usb_windows'],idle=x.get('idle'))

def verify(rows):
    require(Counter(d['case'] for d in rows if d['valid'])==Counter(CASES),'coverage')
    errors=[]
    ok=[]
    peaks=[]
    names=set()
    for doc in rows:
        case=doc['case']
        require(doc['stamp'] not in names,'duplicate')
        names.add(doc['stamp'])
        jobs=doc['run']['jobs']
        require(len(jobs)==1 and jobs[0]['inside']['limits']=={'memory.max':1<<30,'memory.high':768<<20,
             'memory.swap.max':0,'pids.max':64,'cpu.weight':30},'envelope')
        u=jobs[0]['finished']['usage']
        require(not any(u['memory.events'].values()) and not any(u['pids.events'].values()),'events')
        require(all(r['ac'] and not r['thermal_alert'] and max(r['soc'],r['die'])<68000
                    for r in doc['rows']),'AC/thermal')
        peaks.append([max(max(r['soc'],r['die']) for r in doc['rows']),u['memory.peak'],u['pids.peak']])
        t=jobs[0]['result']
        require(t['scenario']==case and t['ok']==doc['valid'] and 0<t['seconds']<18,'run')
        candidate=not case.endswith('-base')
        src=HERE/('../audiopath/candidate/1-launch/appaudio.py' if candidate else '../../sound/tool/appaudio.py')
        require(t['digest']==hashfile(src.resolve()),'source')
        if candidate:require(doc['inputs']['launch.diff']==hashfile((HERE/'../audiopath/patches/1-launch.diff').resolve()),'patch')
        if case.startswith('pulse-api-'):
            require(doc['inputs']['pa-ready.c']==hashfile(HERE/'pa-ready.c'),'pulse probe')
        if not doc['valid']:
            require(case=='pulse-base' and t['sample']=={} and 'pulse_service' in t['checks'][0],'unexpected refusal')
            errors.append(doc['stamp'])
        else:
            ok.append({'run':doc['stamp'],'case':case,'observation':details(case,t['sample'])})
    require(len(errors)==2,'readiness failures')
    return dict(validated=len(ok),failures=errors,max_mC=max(v[0] for v in peaks),
        peak_mib=round(max(v[1] for v in peaks)/1048576,3),tasks_peak=max(v[2] for v in peaks),
        results=ok)
if __name__=='__main__':
    print(json.dumps(verify(records()),allow_nan=False,indent=2))
