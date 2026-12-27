"""Quality of the files compare.py kept, against the source, every frame.   grade.py GROUP [CASE...]
   Camera films: VMAF (the 4K model at 4K, the HD model at 1080p) and SSIM. The made-up film: SSIM only,
   on the bare samples: the chip labels its HEVC Rec. 709, and ffmpeg would otherwise convert colours before comparing."""
import fcntl,json,statistics as st,subprocess as sp,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import LOCK,ROOT
W=ROOT/'work'
def ssim_ref(f):
    p=sp.run(['ffmpeg','-nostdin','-v','error','-i',str(f),'-f','lavfi','-i','testsrc2=size=1920x1080:rate=30','-frames:v','1440','-filter_complex','[0:v]setparams=range=unknown:colorspace=unknown:color_primaries=unknown:color_trc=unknown,format=yuv420p,settb=1/30,setpts=N[a];[1:v]format=yuv420p,settb=1/30,setpts=N[b];[a][b]ssim=stats_file=-:shortest=1','-f','null','-'],capture_output=True,text=True,timeout=150)
    v=[float(l.split('All:')[1].split()[0]) for l in p.stdout.splitlines() if 'All:' in l];assert len(v)>=1440,(len(v),p.stderr[-300:]);v=v[:1440]
    return dict(ssim=round(st.mean(v),6),ssim_worst=round(min(v),6))
def vmaf(f,g):
    s='3840x2160' if g.startswith('uhd') else '1920x1080';w,h=s.split('x');y=W/'dec.yuv';j=W/'points.json'
    try:
        sp.run(['ffmpeg','-nostdin','-v','error','-y','-i',str(f),'-pix_fmt','yuv420p','-fps_mode','passthrough','-f','rawvideo',str(y)],check=True,timeout=120)
        ref=W/('uhd.yuv' if w=='3840' else 'hd.yuv');assert y.stat().st_size==ref.stat().st_size,'frame count'
        m='/usr/share/model/vmaf_4k_v0.6.1.json' if w=='3840' else '/usr/share/model/vmaf_v0.6.1.json'
        sp.run(['vmaf','-r',str(ref),'-d',str(y),'--threads','14','-w',w,'-h',h,'-b','8','-p','420','-m','path='+m,'--feature','float_ssim','-q','--json','-o',str(j)],check=True,timeout=200)
        fr=json.loads(j.read_text())['frames'];v=sorted(x['metrics']['vmaf'] for x in fr);n=len(fr)//4
        return dict(vmaf=round(st.mean(v),2),vmaf_p05=round(v[len(v)//20],2),vmaf_worst=round(v[0],2),ssim=round(st.mean(x['metrics']['float_ssim'] for x in fr),5),shots=[round(st.mean(x['metrics']['vmaf'] for x in fr[i*n:i*n+n]),1) for i in range(4)])
    finally:y.unlink(missing_ok=True);j.unlink(missing_ok=True)
g=sys.argv[1];fs=[W/'out'/f'{g}-{k}.mp4' for k in sys.argv[2:]] or sorted((W/'out').glob(g+'-*.mp4'));d=ROOT/'results/quality.json';seen={}
with open(LOCK) as lk:
    fcntl.flock(lk,fcntl.LOCK_EX);t=time.time()
    for f in fs:
        if '+clock' in f.name and (f.with_name(f.name.replace('+clock',''))).exists():continue
        if time.time()-t>170:print('time is up at',f.name);break
        r=ssim_ref(f) if g.startswith('ref') else vmaf(f,g);r['mbps']=round(f.stat().st_size*8*30/(1440 if g.startswith('ref') else 240)/1e6,2);print(f.stem,r,flush=True);seen[f.stem]=r
o=json.loads(d.read_text()) if d.exists() else {};o.update(seen);d.write_text(json.dumps(o,indent=1))
