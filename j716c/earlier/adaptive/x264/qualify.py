"""Only synthetic frames. Reject any codec choice with a different packet digest."""
import json,sys,re,os,hashlib
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
from trial import capture,sha,need,line
from codec.check import CASES
from x264 import ffmpeg as test
EXTRA=[
 ('testsrc2=size=1920x1080:rate=30','yuv420p','medium',20,16,120,[]),
 ('testsrc2=size=3840x2160:rate=24','yuv420p','fast',21,16,64,[]),
 ('testsrc2=size=1280x720:rate=60','yuv420p','veryfast',24,12,180,['-g','48','-bf','0']),
 ('smptebars=size=720x576:rate=25','yuv420p10le','slow',23,4,90,['-g','25']),
 ('testsrc=size=480x854:rate=30','yuv444p','medium',18,8,60,[]),
 ('testsrc2=size=1280x720:rate=24','yuv420p','medium',0,12,48,['-g','1']),
 ('testsrc2=size=960x540:rate=30','yuv420p','slow',16,12,90,['-tune','grain']),
 ('testsrc2=size=1280x720:rate=30','yuv420p','medium',20,8,90,['-tune','zerolatency']),
]
def commands(program):
    tests=[(*row,48,[]) for row in CASES]+EXTRA
    for src,pix,preset,crf,threads,frames,extra in tests:
        args=['-nostdin','-v','error','-f','lavfi','-i',src,'-frames:v',str(frames),'-pix_fmt',pix,
              '-c:v','libx264','-threads',str(threads),'-preset',preset,'-crf',str(crf),*extra,
              '-f','hash','-hash','sha256','-']
        yield [['/usr/bin/ffmpeg',*args],[str(program),*args],[str(program),'--efficient',*args]]
def validate(jobs,cmds):
    need(len(jobs)==len(cmds)==3 and all(j['argv']==a and j['end']>j['begin'] and
        re.fullmatch(r'SHA256=[0-9a-f]{64}',j['value']) for j,a in zip(jobs,cmds)),'wrong command or missing digest')
    return [j['value']==jobs[0]['value'] for j in jobs]
def run(installed):
    program=(Path.home()/'.local/bin/eyelinux-ffmpeg' if installed else D/'ffmpeg.py')
    need(sha(program)==sha(D/'ffmpeg.py') and os.access(program,os.X_OK),'launcher drift')
    before=list(sorted(os.sched_getaffinity(0)))
    test.verified_argv()
    with capture('x264-qualify') as r:
        folder=r.folder
        r.limit=75
        line(r.log,event='plan',program=str(program),digest=sha(program),
             library=test.CHECK[test.LIB/test.SONAME],affinity=before)
        r.settle('S',3,58)
        for i,cmds in enumerate(commands(program)):
            r.wait(.15,lambda v:v['C']<60 and v['request']==v['applied']==2100)
            jobs=[r.run(cmd,12) for cmd in cmds]
            ok=validate(jobs,cmds)
            line(r.log,event='quality',case=i,jobs=jobs,equal=ok)
            print(i,cmds[0][7],ok,flush=True)
        need(sorted(os.sched_getaffinity(0))==before,'caller affinity changed')
    report(folder)
def report(folder):
    begin,plan,*items,last=map(json.loads,(folder/'events.jsonl').read_bytes().splitlines())
    receipt=json.loads((folder/'complete').read_bytes())
    # Keep the historical Clang screening reproducible even though its later
    # 1,440-frame test failed and the trial library was not retained here.
    old=folder.name=='x264-qualify-x1dydkvx'
    script=D.parent/'runs'/folder.name/'experimental-wrapper.txt' if old else D/'ffmpeg.py'
    lib=('3e65d8e2890b5bf52841d55daf0ebc6826d91287a72644ec6e0f8e7c33cf9483' if old
         else test.CHECK[test.LIB/test.SONAME])
    need(all(begin['service'][k]==receipt[k] for k in ('MainPID','NRestarts')) and
         begin['original']==last['mode'] and last['level']==begin['level'] and
         last['event']=='restored' and plan['digest']==sha(script) and
         plan['library']==lib and plan['affinity']==list(range(18)),'incorrect controls')
    trace=list(map(json.loads,(folder/'data.jsonl').read_bytes().splitlines()))
    need(all(r['ac'] and r['panel']==trace[0]['panel'] and max(r['C'],r['temp'])<75 and
             not any(r['events'].get(k)for k in ('sensor-lost','down','hard'))for r in trace),'environment')
    cases=[]
    for i,(e,cmd) in enumerate(zip((x for x in items if x['event']=='quality'),commands(plan['program']),strict=True)):
        active=[v for v in trace if e['jobs'][0]['begin']<=v['t']<=e['jobs'][-1]['end']]
        need(active and all(v['mode']=='S' and v['request']==2100 and v['high']==[1992,1992,1980]
             for v in active),'profile drift')
        ok=validate(e['jobs'],cmd)
        need(e['case']==i and ok==e['equal'],'replay mismatch')
        cases.append(dict(number=i,usual=ok[1],efficient=ok[2],sha256=e['jobs'][0]['value']))
    data=dict(plan=plan,cases=cases,usual=sum(x['usual']for x in cases),efficient=sum(x['efficient']for x in cases),
              peak_C=max(x['C']for x in trace),sources={f:sha(folder/f)for f in ('events.jsonl','data.jsonl','complete')})
    (folder/'report.json').write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
    print('Current',data['usual'],'efficient',data['efficient'],'of',len(cases),'matching reference.')
    return data
if __name__=='__main__':
    if sys.argv[1:]==['--run']:run(False)
    elif sys.argv[1:]==['--installed']:run(True)
    elif len(sys.argv)==3 and sys.argv[1]=='--report':report(Path(sys.argv[2]))
    else:raise SystemExit('Use --run, --installed or --report PATH')
