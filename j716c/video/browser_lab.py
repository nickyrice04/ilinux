"""Private, invisible Chromium for checks: which processes exist, how each is confined, which decoder ran, what was dropped.
Usage: browser_lab.py OUT.json [--decoder] [--devices] [--grid=N] [--secs=S] CLIP...
  --decoder   the set-up that would be installed (separate sandboxed decoder process); without it: Chromium as it is today
  --devices   let it see the real /dev (only the coordinator's live scripts use this); without it no camera or video node exists"""
import fcntl,json,os,re,shutil,signal,subprocess as sp,sys,tempfile,time
from pathlib import Path
from browser_probe import CDP,Display,HEAD
H=Path(__file__).resolve().parent; W=H/'work'
FEATS='AcceleratedVideoDecoder,UseOutOfProcessVideoDecoding'
FAKE=True
NS=('user','pid','net','mnt','ipc')
def family(root):
    kids={}
    for p in Path('/proc').glob('[0-9]*'):
        try: kids.setdefault(int(re.search(r'^PPid:\s+(\d+)',(p/'status').read_text(),re.M)[1]),[]).append(int(p.name))
        except (OSError,TypeError): pass
    out=[]; todo=[root]
    while todo: x=todo.pop(); out.append(x); todo+=kids.get(x,[])
    return out
def confinement(root):
    """One line per Chromium process: type, seccomp filter on or off, own namespaces, our library, open video nodes."""
    mine={n:os.readlink(f'/proc/self/ns/{n}') for n in NS}; rows=[]
    for pid in family(root):
        d=Path('/proc')/str(pid)
        try: a=(d/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace'); s=(d/'status').read_text()
        except OSError: continue
        if 'chromium' not in a.split(' ')[0]: continue
        g=lambda k:(re.search(r'--'+k+r'=([^ ]+)',a) or [None,None])[1]
        x=dict(pid=pid,type=g('type') or 'browser',sub=(g('utility-sub-type') or '').split('.')[-1] or None,sandbox=g('service-sandbox-type'),seccomp=int(re.search(r'^Seccomp:\s+(\d)',s,re.M)[1]),plain_zygote='--no-zygote-sandbox' in a or None)
        try: x['own_ns']=[n for n in NS if os.readlink(d/'ns'/n)!=mine[n]]
        except OSError: x['own_ns']='unreadable'
        try: m=(d/'maps').read_text(); x['library']='chromium-video' in m
        except OSError: x['library']='unreadable'
        try: x['video_nodes']=sorted({os.readlink(f) for f in (d/'fd').iterdir() if re.match(r'/dev/(video|media)',os.readlink(f))})
        except OSError: x['video_nodes']='unreadable'
        try: x['env_preload']=b'LD_PRELOAD=' in (d/'environ').read_bytes()
        except OSError: x['env_preload']='unreadable'
        rows.append({k:v for k,v in x.items() if v is not None})
    return rows
CALL='''<canvas id=c width=1280 height=720 style="width:49%"></canvas><video muted autoplay style="width:49%"></video><script>window.L=[];(async()=>{const x=c.getContext('2d');let n=0;setInterval(()=>{x.fillStyle='hsl('+(n*3%360)+' 60% 50%)';x.fillRect(0,0,1280,720);x.fillStyle='#fff';x.fillRect(n*7%1200,n*5%640,80,80);n++},33);
const a=new RTCPeerConnection,b=new RTCPeerConnection;a.onicecandidate=e=>b.addIceCandidate(e.candidate);b.onicecandidate=e=>a.addIceCandidate(e.candidate);const v=document.querySelector('video');b.ontrack=e=>v.srcObject=new MediaStream([e.track]);
const k=c.captureStream(30).getVideoTracks()[0];k.contentHint='detail';const t=a.addTransceiver(k,{sendEncodings:[{maxBitrate:3e6}]});{const p=t.sender.getParameters();p.degradationPreference='maintain-resolution';await t.sender.setParameters(p)}const all=RTCRtpReceiver.getCapabilities('video').codecs;t.setCodecPreferences(all.filter(k=>k.mimeType=='video/KIND'));
await a.setLocalDescription();await b.setRemoteDescription(a.localDescription);await b.setLocalDescription();await a.setRemoteDescription(b.localDescription);
setInterval(async()=>{for(const s of(await b.getStats()).values())if(s.type=='inbound-rtp')window.S={decoder:s.decoderImplementation,efficient:s.powerEfficientDecoder,decoded:s.framesDecoded,dropped:s.framesDropped,fps:s.framesPerSecond,size:[s.frameWidth,s.frameHeight],freezes:s.freezeCount}},300)})().catch(e=>L.push([0,'call',0,String(e)]))</script>'''
def page(clips,grid):
    if clips[0].startswith('call:'): return CALL.replace('KIND',clips[0][5:])
    cells=''.join(f'<video muted autoplay loop style="width:{100//grid}%;float:left" src="file://{c}"></video>' for c in clips)
    return '<body style="margin:0;background:#000">'+cells+'''<script>window.L=[];document.querySelectorAll('video').forEach((v,i)=>{for(const e of['error','stalled','playing'])v.addEventListener(e,()=>L.push([i,e,Math.round(performance.now()),+v.currentTime.toFixed(2),v.error&&v.error.message]))})</script>'''
STATE='''JSON.stringify([...document.querySelectorAll('video')].map(v=>{const q=v.getVideoPlaybackQuality();return[q.totalVideoFrames,q.droppedVideoFrames,v.currentTime,v.error&&v.error.message,v.videoWidth,v.videoHeight]}))'''
TIMES=(1.5,.25,1.0)
TOUR='''(async()=>{const w=m=>new Promise(r=>setTimeout(r,m)),v=document.querySelector('video');if(!v||v.error||!v.src)return null;const o={pictures:[]};v.loop=false;v.pause();await w(60);let a=v.currentTime;await w(250);o.paused=Math.abs(v.currentTime-a)<.001;if(v.ended||v.duration-v.currentTime<.6)v.currentTime=.1;a=v.currentTime;await v.play();await w(400);o.resumed=Math.abs(v.currentTime-a)>.1;v.pause();for(const t of TIMES){await new Promise(r=>{v.onseeked=r;v.currentTime=t;setTimeout(r,2500)});await w(200);const c=document.createElement('canvas');c.width=64;c.height=36;const x=c.getContext('2d');x.drawImage(v,0,0,64,36);o.pictures.push([...x.getImageData(0,0,64,36).data].filter((_,i)=>i%4<3))}o.error=v.error&&v.error.message;return JSON.stringify(o)})().catch(e=>JSON.stringify({error:String(e),pictures:[]}))'''.replace('TIMES',json.dumps(TIMES))
STILL='''(async()=>{const v=document.querySelector('video');if(!v||v.error||!v.src)return null;v.loop=false;v.pause();await new Promise(r=>{v.onseeked=r;v.currentTime=Math.min(1,v.duration/2);setTimeout(r,2500)});await new Promise(r=>setTimeout(r,200));const c=document.createElement('canvas');c.width=64;c.height=36;const x=c.getContext('2d');x.drawImage(v,0,0,64,36);return JSON.stringify([...x.getImageData(0,0,64,36).data].filter((_,i)=>i%4<3))})().catch(e=>JSON.stringify(String(e)))'''
def args_for(tmp,decoder,zygote):
    f=HEAD+(','+FEATS if decoder else '')
    return ['/usr/lib/chromium/chromium','--ozone-platform=wayland','--start-fullscreen','--remote-debugging-pipe','--user-data-dir='+tmp,'--no-first-run','--no-default-browser-check','--password-store=basic','--disable-background-networking','--disable-component-update','--disable-sync','--disable-extensions','--disable-features=WebRtcHideLocalIpsWithMdns','--allow-file-access-from-files','--mute-audio','--deny-permission-prompts','--host-resolver-rules=MAP * ~NOTFOUND','--autoplay-policy=no-user-gesture-required','--enable-logging=stderr','--log-level=1','--vmodule=*v4l2*=1,*oop_video*=2,*sandbox_linux*=1',*(['--zygote-cmd-prefix='+str(zygote)] if decoder else []),'--enable-features='+f,'about:blank']
def zygote_copy(fake=False,lib=None):
    """The installed starter with only the library path changed to the copy in this folder. fake: with the stand-in decoder below it."""
    z=W/'chromium-zygote'; t=(H/'install/chromium-zygote').read_text().replace('/usr/local/lib/eyelinux-video/',str(H/'install')+'/')
    if lib: t=t.replace(str(H/'install/chromium-video.so'),str(lib))
    if fake: t=t.replace('LD_PRELOAD="$lib"',f'LD_PRELOAD="$lib:{W}/fakedec.so"')
    z.write_text(t); z.chmod(0o755); return z
def run(groups,secs,decoder,screen,devices=False,tick=lambda:None,zygote=None,on_play=None,grid=1,still=False,tour=False,fake=None,lib=None):
    """groups: list of clip lists; each list is shown together on one page. still: jump to a fixed frame at the end and keep a small picture of it.
    tour: pause, go on, then jump to three places (forward and back) and keep a small picture of each.
    fake: settings for the stand-in decoder (fakedec.c), never together with devices."""
    W.mkdir(exist_ok=True); tmp=tempfile.mkdtemp(prefix='chrome.',dir=W); out=dict(decoder_process=decoder,pages=[])
    args=args_for(tmp,decoder,zygote or zygote_copy(fake is not None,lib)); env={k:v for k,v in os.environ.items() if k in('PATH','HOME','LANG')}; env.update(screen.env,CHROMIUM_VIDEO_LOG='1',**(fake or {}))
    if not devices: args=['bwrap','--bind','/','/','--dev','/dev','--dev-bind','/dev/dri/renderD128','/dev/dri/renderD128',*(['--symlink','/dev/null','/dev/video-dec0'] if FAKE or fake is not None else []),*(['--symlink','/dev/null','/dev/media-dec0','--dev-bind','/dev/udmabuf','/dev/udmabuf'] if fake is not None else []),'--',*args]
    a,b=os.pipe(); c,d=os.pipe(); hi=[fcntl.fcntl(f,fcntl.F_DUPFD_CLOEXEC,20) for f in(a,d)]; os.close(a); os.close(d); log=W/'chrome.log'; lf=open(log,'wb')
    p=sp.Popen(['/usr/bin/bash','-c','x=$1 y=$2; shift 2; exec "$@" 3<&"$x" 4>&"$y"','b',str(hi[0]),str(hi[1]),*args],pass_fds=hi,stdin=sp.DEVNULL,stdout=lf,stderr=sp.STDOUT,env=env,start_new_session=True)
    for f in hi: os.close(f)
    try:
        q=CDP(b,c); info=q.call('SystemInfo.getInfo',t=25)['gpu']; out['gpu_field_sandboxed']=info.get('auxAttributes',{}).get('sandboxed'); out['video_decode']=info.get('featureStatus',{}).get('video_decode')
        for clips in groups:
            clips=[x if x.startswith('call:') else str(Path(x).resolve()) for x in clips]; pg=Path(tmp)/'p.html'; pg.write_text(page(clips,grid))
            t=q.call('Target.createTarget',dict(url='about:blank'))['targetId']; s=q.call('Target.attachToTarget',dict(targetId=t,flatten=True))['sessionId']
            seen=log.read_text(errors='replace').count('four more picture buffers') if log.exists() else 0; q.ev.clear(); q.call('Media.enable',sid=s); q.call('Page.enable',sid=s); q.call('Page.navigate',dict(url='file://'+str(pg)),sid=s)
            js=lambda e:q.call('Runtime.evaluate',dict(expression=e,returnByValue=True),sid=s)['result'].get('value')
            end=time.monotonic()+8
            while time.monotonic()<end and not js("[...document.querySelectorAll('video')].every(v=>v.currentTime>.3||v.error)"): tick(); time.sleep(.05)
            x=json.loads(js(STATE) or '[]'); t0=time.monotonic()
            if on_play: on_play(p.pid)
            while time.monotonic()<t0+secs: tick(); q.pump(.05)
            y=json.loads(js(STATE) or '[]'); el=time.monotonic()-t0; pic=json.loads(q.call('Runtime.evaluate',dict(expression=STILL,returnByValue=True,awaitPromise=True),sid=s)['result'].get('value') or 'null') if still else None
            trip=json.loads(q.call('Runtime.evaluate',dict(expression=TOUR,returnByValue=True,awaitPromise=True),sid=s)['result'].get('value') or 'null') if tour else None
            pl={}; errs=[]
            for e in q.ev:
                if e['method']=='Media.playerPropertiesChanged':
                    for r in e['params']['properties']: pl.setdefault(e['params']['playerId'],{})[r['name']]=r['value']
                if e['method']=='Media.playerErrorsRaised': errs.append(json.dumps(e['params'].get('errors'))[:400])
                if e['method']=='Media.playerMessagesLogged': errs+=[m['message'][:200] for m in e['params']['messages'] if m['level'] in('warning','error')]
            names=[v.get('kVideoDecoderName') for v in pl.values()]
            out['pages'].append(dict(clips=[Path(x).name for x in clips],decoders=names,platform=[v.get('kIsPlatformVideoDecoder') for v in pl.values()],seconds=round(el,2),videos=[dict(frames=j[0]-i[0],dropped=j[1]-i[1],moved=round(j[2]-i[2],2),error=j[3],size=j[4:6]) for i,j in zip(x,y)],still=pic,tour=trip,hardware_streams_started=log.read_text(errors='replace').count('four more picture buffers')-seen,call=json.loads(js('JSON.stringify(window.S||null)') or 'null'),events=json.loads(js('JSON.stringify(L)') or '[]')[-8:],messages=errs[:8]))
            if len(out['pages'])==1: out['processes']=confinement(p.pid)
            q.call('Target.closeTarget',dict(targetId=t)); time.sleep(.2)
        out['alive_at_end']=p.poll() is None
        try: q.call('Browser.close',t=4)
        except Exception: pass
    except Exception as e: out['failed']=f'{type(e).__name__}: {e}'
    finally:
        for sig in (signal.SIGTERM,signal.SIGKILL):
            try: p.wait(4); break
            except sp.TimeoutExpired:
                try: os.killpg(p.pid,sig)
                except ProcessLookupError: pass
        try: os.killpg(p.pid,signal.SIGKILL)
        except (ProcessLookupError,PermissionError): pass
        os.close(b); os.close(c); lf.close(); shutil.rmtree(tmp,ignore_errors=True)
        out['library_said']={k:v for k,v in ((m,log.read_text(errors='replace').count('chromium-video: '+m)) for m in('film grain','more than 8 bits','a frame failed','four more','no decoder here','opened')) if v}
        out['log']=[l[-240:] for l in log.read_text(errors='replace').splitlines() if re.search(r'chromium-video|Requesting|sandbox|OOPVD|Oops|GPU process exited|crash|SIGSYS|seccomp|Failed to (open|alloc)|not decode|decode error',l,re.I)][:40]
    return out
if __name__=='__main__':
    o=[x for x in sys.argv[1:] if x.startswith('--')]; a=[x for x in sys.argv[1:] if not x.startswith('--')]; g=next((int(x[7:]) for x in o if x.startswith('--grid=')),0); secs=next((float(x[7:]) for x in o if x.startswith('--secs=')),2.5)
    FAKE='--no-node' not in o
    with Display() as d: r=run([a[1:]] if g else [[c] for c in a[1:]],secs,'--decoder' in o,d,devices='--devices' in o,grid=g or 1)
    Path(a[0]).write_text(json.dumps(r,indent=1)+'\n'); print(json.dumps(r,indent=1))
