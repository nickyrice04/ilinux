"""Whole exports with the stock ffmpeg: chip against processor. Time, whole-Mac energy, bit rate; keeps one output of each for grade.py.
   compare.py GROUP REPEATS     Holds the lab lock. Stops at the first new kernel message (firewall lines ignored).
   "+clock" runs keep one CPU busy, which raises the fabric clock as the patched driver would. Their ENERGY is therefore too high."""
import fcntl,hashlib,json,os,signal,subprocess as sp,sys,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import klog,LOCK,ROOT
W=ROOT/'work';OUT=W/'out';OUT.mkdir(exist_ok=True)
P=next(p for p in Path('/sys/class/hwmon').glob('hwmon*/power*_label') if 'Total System' in p.read_text());P=P.with_name(P.name.replace('_label','_input'))
S=[];FF=['/usr/bin/ffmpeg','-nostdin','-v','error','-y']
def sample():
    while True:S.append((time.monotonic(),int(P.read_text())/1e6));time.sleep(.1)
def joules(a,b):
    q=[x for x in S if a-.15<=x[0]<=b+.15];return sum((t2-t1)*(w1+w2)/2 for (t1,w1),(t2,w2) in zip(q,q[1:]))*(b-a)/(q[-1][0]-q[0][0])
def raw(f,s):return ['-f','rawvideo','-pix_fmt','yuv420p','-s',s,'-r','30','-i',str(W/f)]
REF=['-f','lavfi','-i','testsrc2=size=1920x1080:rate=30'];CAP=['-num_capture_buffers','16','-pix_fmt','nv12']
def x4(p):return ['-c:v','libx264','-preset',p,'-pix_fmt','yuv420p','-bf','0']
def x5(p):return ['-c:v','libx265','-preset',p,'-pix_fmt','yuv420p','-x265-params','log-level=none']
c4=['-c:v','h264_v4l2m2m',*CAP,'-bf','0'];c5=['-c:v','hevc_v4l2m2m',*CAP,'-bf','0']
G=dict(
 ref264=(REF,1440,'10M',{'chip':c4,'chip+clock':c4,'x264-veryfast':x4('veryfast')}),
 ref265=(REF,1440,'10M',{'chip':c5,'chip+clock':c5,'x265-ultrafast':x5('ultrafast'),'x265-superfast':x5('superfast'),'x265-medium':x5('medium')}),
 uhd264=(raw('uhd.yuv','3840x2160'),240,'40M',{'chip':c4,'chip+clock':c4,'x264-superfast':x4('superfast'),'x264-veryfast':x4('veryfast'),'x264-medium':x4('medium')}),
 uhd265=(raw('uhd.yuv','3840x2160'),240,'20M',{'chip':c5,'chip+clock':c5,'x265-ultrafast':x5('ultrafast'),'x265-superfast':x5('superfast'),'x265-medium':x5('medium')}),
 hd264=(raw('hd.yuv','1920x1080'),240,'10M',{'chip':c4,'chip+clock':c4,'x264-superfast':x4('superfast'),'x264-veryfast':x4('veryfast'),'x264-medium':x4('medium')}),
 hd265=(raw('hd.yuv','1920x1080'),240,'5M',{'chip':c5,'chip+clock':c5,'x265-ultrafast':x5('ultrafast'),'x265-superfast':x5('superfast'),'x265-medium':x5('medium')}))
def at(c,r):return [*c,'-g','30','-b:v',r]
G.update(  # own bit rates: the chip given what the processor really used, and Omarchy's own Transcode commands
 uhdmatch=(raw('uhd.yuv','3840x2160'),240,None,{'omarchy-4k':['-c:v','libx265','-preset','slow','-crf','24','-pix_fmt','yuv420p','-x265-params','log-level=none'],'chip-24M+clock':at(c5,'24M'),'chip-30M+clock':at(c5,'30M'),'chip-40M+clock':at(c5,'40M'),'chip264-45M+clock':at(c4,'45M')}),
 hdmatch=(raw('hd.yuv','1920x1080'),240,None,{'omarchy-1080p':['-c:v','libx264','-preset','fast','-crf','23','-pix_fmt','yuv420p'],'chip-6.4M+clock':at(c5,'6.4M'),'chip-8M+clock':at(c5,'8M'),'chip264-11.5M+clock':at(c4,'11.5M')}))
CAM=str(W/'edge/cam4k.mp4')   # 8 s of 4K camera film in H.264 with sound. '!' = a whole command, output name added
G['real']=([],240,None,{'omarchy-transcode-4k':['!',*FF,'-i',CAM,'-vf','scale=-2:2160','-c:v','libx265','-preset','slow','-crf','24','-c:a','aac','-b:a','192k','-movflags','+faststart'],
 'eyelinux-hevc':['!',str(ROOT/'command/eyelinux-hevc'),CAM]})
def main():
    g,rep=sys.argv[1],int(sys.argv[2]);src,n,rate,cases=G[g];res=[]
    with open(LOCK) as lk:
        signal.signal(signal.SIGALRM,lambda *_:sys.exit('lock busy'));signal.alarm(1700);fcntl.flock(lk,fcntl.LOCK_EX);signal.alarm(0)
        t0=time.time();base=len(klog());threading.Thread(target=sample,daemon=True).start();ks=list(cases);last={}
        for r in range(rep):
            for k in (ks if r%2==0 else ks[::-1]):
                if time.time()-t0+last.get(k,0)>215:print('time is up, skipped',k,r);continue
                f=OUT/f'{g}-{k}.mp4';time.sleep(2.5);idle=joules(time.monotonic()-2,time.monotonic())/2
                spin=sp.Popen([str(ROOT/'tools/spin'),'12']) if '+clock' in k else None
                try:
                    if spin:time.sleep(.3)
                    f.unlink(missing_ok=True);a=time.monotonic();p=sp.run([*cases[k][1:],str(f)] if cases[k][0]=='!' else [*FF,*src,'-frames:v',str(n),*cases[k],*(['-g','30','-b:v',rate] if rate else []),str(f)],capture_output=True,text=True,timeout=150);b=time.monotonic()
                finally:
                    if spin:spin.kill();spin.wait()
                last[k]=b-a+7;time.sleep(4.1)
                q=dict(group=g,case=k,run=r,s=round(b-a,3),fps=round(n/(b-a),1),J_plus4=round(joules(a,b+4),1),idle_W=round(idle,2),mbps=round(f.stat().st_size*8*30/n/1e6,2) if f.exists() else None,sha=hashlib.sha256(f.read_bytes()).hexdigest()[:16] if f.exists() else None)
                q['J_job']=round(q['J_plus4']-idle*(b-a+4),1);res.append(q);new=klog()[base:]
                print({x:q[x] for x in('case','s','fps','J_plus4','J_job','mbps','sha')},p.stderr.strip()[-200:],flush=True)
                if p.returncode or new:q.update(error=p.stderr[-500:],kernel=new);print('STOP',p.returncode,*new[:5],sep='\n');r=99;break
            if r==99:break
    d=ROOT/'results'/f'compare-{g}.json';d.write_text(json.dumps(dict(when=time.strftime('%F %T'),kernel=os.uname().release,frames=n,rate=rate,runs=res),indent=1))
if __name__=='__main__':main()
