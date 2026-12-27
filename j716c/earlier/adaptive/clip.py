"""Check the installed AC controls on the real 1,440-frame constant-bitrate test.

Only pre-existing Apple AVE and software encoders are used. No firmware or
device changes. Keep only readings and hashes, never the generated movies.
"""
import argparse,json,sys,statistics as st,tempfile,time
from pathlib import Path
from collections import defaultdict
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from trial import need,lab,c,capture,line,recover,sha
import placement
ROOT=Path.home()/'eyelinux'
VD=ROOT/'benchmarks/match/video'
need(sha(VD/'video.py')=='1b526d9eb26000027645d0bc3dea73631c59a1f5c4b36968be790072c7a9f66e','changed video protocol')
sys.path.insert(0,str(VD))
import video
DIGEST={'cpu':'8416928d9ee5af6d60234c106f63b3b2858dd00b44aeb5f61fa92b21a6b62bea',
        'ave':'d3b0c570c852f0decb76cec31713ecb7588238fc8ff7a1fd8ccdf09bfc09c34a'}
NATIVE=str(Path.home()/'.local/bin/eyelinux-ffmpeg')
# Profile, encoder, native x264, number of filter threads (zero = FFmpeg default).
OPTIONS={'S':('S','cpu',False,0),'H':('H','cpu',False,0),'F':('H','cpu',True,0),
         'E':('H','cpu',True,0),'P':('H','cpu',False,0),'C':('H','cpu',False,0),
         'U':('H','cpu',False,0),'Q':('J','cpu',True,0),
         'W':('H','cpu',False,0),'Z':('H','cpu',True,0),
         'B':('S','cpu',True,0),'J':('J','cpu',True,0),'V':('S','ave',False,0),
         'A':('H','ave',False,0),'1':('H','ave',False,1),'2':('H','ave',False,2),
         '4':('H','ave',False,4),'8':('H','ave',False,8),
         'K':('H','ave',False,1),'Y':('H','ave',False,1)}
# Test the threads feeding AVE without changing any kernel thread or driver.
AFFINITY={'D':'15','R':'14,15','T':'12-17','L':'2','N':'2,4','M':'2,15'}
OPTIONS.update({k:OPTIONS['K'] for k in AFFINITY})
QUEUE={k:(8,8)for k in ['K',*AFFINITY]}
QUEUE['Y']=(16,16)
REFERENCE=ROOT/'build/match/raw/e1-encoding/events.jsonl'

def expected(kind):
    name={'cpu':'encode-cpu-','ave':'encode-v4l2m2m-'}[kind]
    refs=[e for e in map(json.loads,REFERENCE.read_bytes().splitlines()) if
          e['event']=='quality' and e['name'].startswith(name)]
    need(len(refs)==4 and all(e['frames']==1440 and e['max_gop']==30 and e['keyframes']==48 and
         e['b_frames']==0 and e['sha256']==DIGEST[kind] and e['ssim']>.99 for e in refs),'reference mismatch')
    return {k:refs[0][k] for k in ('sha256','ssim','mbps','frames','worst_frame_ssim','max_gop','keyframes','b_frames')}

def expected_bytes(kind):
    ref=expected(kind)
    return round(ref['mbps']*1_000_000*ref['frames']/(8*video.FPS))

def args(label,file):
    code,kind,native,threads=OPTIONS[label]
    cmd=video.encode_args('v4l2m2m' if kind=='ave' else 'cpu',file)
    if kind=='cpu':
        need(placement.VARIANTS[label][0]==code,'wrong CPU profile')
        return [*placement.prefix(label),*cmd]
    if kind=='ave':
        n=cmd.index('-g')
        cmd=cmd[:n]+['-pix_fmt','nv12']+cmd[n:]
        if label in QUEUE:
            output,encoded=QUEUE[label]
            cmd=cmd[:n]+['-num_output_buffers',str(output),'-num_capture_buffers',str(encoded)]+cmd[n:]
        if threads:cmd=['-filter_threads',str(threads)]+cmd
    prefix=[placement.AFFINITY,'-c',AFFINITY[label]] if label in AFFINITY else []
    return [*prefix,'/usr/bin/ffmpeg',*cmd]
def data(trace,e):
    job=e['job']
    key=e['label']
    code,kind,_,threads=OPTIONS[key]
    a,b=job['begin'],job['end']
    need(e['code']==code and e['sha256']==DIGEST[kind] and e['size']==expected_bytes(kind),
         'wrong bitstream, size or policy')
    need(job['argv']==args(key,job['argv'][-1]) and job['value']=='' and 1<b-a<23,'incorrect arguments or time')
    q=[x for x in trace if a<=x['t']<=b]
    need(q and all(x['mode']==code for x in q),'unexpected profile')
    if code=='S':need(all(x['high']==[1992,1992,1980] and x['request']==2100 for x in q),'stock changed')
    done=lab.window(trace,a,b+4)
    fixed=lab.window(trace,a,a+24)
    need(min(done['updates'],fixed['updates'])>=5,'energy meter')
    m=dict(s=b-a,fps=1440/(b-a),J=done['J'],equal_J=fixed['J'],C=max(fixed['peak'],done['peak']),
           base_W=lab.window(trace,a-3,a)['W'],cores=st.mean(x['busy'] for x in q),
           boosted_pct=100*st.mean(x['high'][0]>1992 for x in q),
           max_request=max(x['request']for x in q),**recover(trace,a,b))
    need(m['restored_s'] is not None,'no recovery')
    return m
def compare(seq):
    need(0<len(seq)<=32 and set(seq)<=set(OPTIONS),'unknown labels')
    programs=placement.validate(''.join(k for k in seq if OPTIONS[k][1]=='cpu') or 'S')
    for kind in set(OPTIONS[k][1]for k in seq):expected(kind)
    if any(OPTIONS[k][1]=='ave' for k in seq):
        need(Path('/sys/class/video4linux/video12/name').read_text().strip()=='apple-ave','no installed AVE')
    with capture('clip') as r:
        folder=r.folder
        line(r.log,event='plan',options=seq,builds=programs,quality=sha(REFERENCE))
        for label in seq:
            code,kind,native,threads=OPTIONS[label]
            r.settle(code,4.5,58)
            mark=max(0,len(r.obs)-45)
            with tempfile.TemporaryDirectory(dir=r.folder) as tmp:
                file=Path(tmp)/'clip.h264'
                job=r.run(args(label,file),24)
                a,b=job['begin'],job['end']
                r.wait(max(a+24,b+4)-time.monotonic()+.2,lambda q:q['request']==q['applied']==2100)
                event=dict(event='clip',code=code,label=label,job=job,sha256=sha(file),size=file.stat().st_size)
                if event['sha256']!=DIGEST[kind]:
                    line(r.log,**event)
                    raise RuntimeError('different encoded output')
                record=data(r.obs[mark:],event)
                line(r.log,**event,metrics=record)
                print(label,*(f'{k}={v:.2f}' for k,v in record.items()
                              if k in ('s','J','equal_J','C','cores','boosted_pct')),flush=True)
    report(folder)
def report(folder):
    events=[json.loads(r)for r in (folder/'events.jsonl').read_bytes().splitlines()]
    rows=[json.loads(r)for r in (folder/'data.jsonl').read_bytes().splitlines()]
    first,plan,last=events[0],events[1],events[-1]
    need(plan['event']=='plan' and plan['quality']==sha(REFERENCE) and
         plan['options']==''.join(e['label'] for e in events if e['event']=='clip'),'different sequence')
    receipt=json.loads((folder/'complete').read_bytes())
    need(first['original']==last['mode'] and last['event']=='restored' and last['level']==first['level'] and
         all(receipt[k]==first['service'][k] for k in ('MainPID','NRestarts')),'restoration')
    need(all(r['ac'] and r['panel']==rows[0]['panel'] and r['C']<80 and -.5<r['age']<2.8 and
             not any(r['events'].get(k)for k in ('down','hard','sensor-lost'))for r in rows),'environment')
    cases=[]
    grouped=defaultdict(list)
    refs={}
    for e in events:
        if e['event']!='clip':continue
        r=data(rows,e)
        key=e['label']
        need(r==e['metrics'],'different integration')
        refs[key]=expected(OPTIONS[key][1])
        cases.append(dict(code=key,**r))
        grouped[key].append(r)
    need(cases,'no clips')
    metrics={k:{q:st.median(x[q]for x in v if x[q] is not None) for q in v[0] if
                any(x[q] is not None for x in v)} for k,v in grouped.items()}
    info=dict(order=''.join(x['code'] for x in cases),metrics=metrics,cases=cases,same_streams=refs,plan=plan,
              peak_C=max(x['C']for x in rows),level=first['level'],
              sources={n:sha(folder/n)for n in ('complete','events.jsonl','data.jsonl')})
    (folder/'report.json').write_text(json.dumps(info,indent=2,allow_nan=False)+'\n')
    for k,x in metrics.items():
        print(k,*(f'{t}={x[t]:.2f}'for t in ('s','fps','J','equal_J','C','boosted_pct')))
    return info
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('sequence',nargs='?')
    parser.add_argument('--report',type=Path)
    opt=parser.parse_args()
    if opt.report:report(opt.report)
    else:compare(opt.sequence)
