"""Plays clips in a private headless Chromium and reports which decoder ran and how many frames were dropped.
Usage: browser_probe.py OUT.json SECONDS [--hw] [--shim] CLIP..."""
import fcntl,json,os,re,select,shutil,signal,subprocess as sp,sys,tempfile,time
from pathlib import Path
H=Path(__file__).resolve().parent
HEAD="TouchpadOverscrollHistoryNavigation,OverlayScrollbar"
class CDP:
    def __init__(s,w,r): s.w,s.r,s.buf,s.n,s.ev=w,r,b'',0,[]
    def pump(s,t):
        if select.select([s.r],[],[],t)[0]:
            d=os.read(s.r,1<<20)
            if not d: raise RuntimeError('browser closed')
            s.buf+=d
    def call(s,m,p=None,sid=None,t=15):
        s.n+=1; i=s.n; q=dict(id=i,method=m,params=p or {}); 
        if sid: q['sessionId']=sid
        os.write(s.w,json.dumps(q).encode()+b'\0'); end=time.monotonic()+t
        while True:
            while b'\0' in s.buf:
                raw,s.buf=s.buf.split(b'\0',1); x=json.loads(raw)
                if x.get('id')==i:
                    if 'error' in x: raise RuntimeError(m+': '+x['error'].get('message',''))
                    return x.get('result',{})
                if 'method' in x and len(s.ev)<4000: s.ev.append(x)
            if time.monotonic()>end: raise TimeoutError(m)
            s.pump(.1)
DEPS=H.parent.parent/'desktop/lab/deps'
class Display:
    """A private, invisible Sway screen, 3456x2160 at 60 Hz, drawn by the real GPU. Never touches the desktop."""
    def __enter__(s):
        s.d=Path(tempfile.mkdtemp(prefix='s.',dir=H/'work')); (s.d/'c').write_text('output HEADLESS-1 mode 3456x2160@60Hz scale 2\ndefault_border none\nxwayland disable\n')
        env={k:v for k,v in os.environ.items() if k in('HOME','LANG')}; b=DEPS/'sway/usr/bin'
        env.update(PATH=f'{b}:/usr/bin',LD_LIBRARY_PATH=':'.join(str(DEPS/k/'usr/lib') for k in('wlroots0.20','libliftoff','libdisplay-info')),XDG_RUNTIME_DIR=str(s.d),WLR_BACKENDS='headless',WLR_LIBINPUT_NO_DEVICES='1',WLR_HEADLESS_OUTPUTS='1',WLR_RENDERER='gles2',WLR_RENDER_DRM_DEVICE='/dev/dri/renderD128')
        s.p=sp.Popen([str(b/'sway'),'-c',str(s.d/'c')],env=env,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=open(H/'work/sway.log','wb'),start_new_session=True); end=time.monotonic()+6
        while time.monotonic()<end and s.p.poll() is None:
            w=[x for x in s.d.glob('wayland-*') if x.is_socket()]
            if w: time.sleep(.3); s.env=dict(XDG_RUNTIME_DIR=str(s.d),WAYLAND_DISPLAY=w[0].name); return s
            time.sleep(.05)
        s.__exit__(); raise RuntimeError('private screen did not start')
    def __exit__(s,*a):
        s.p.terminate()
        try: s.p.wait(3)
        except sp.TimeoutExpired: s.p.kill(); s.p.wait()
        shutil.rmtree(s.d,ignore_errors=True)
def run(clips,secs,hw=False,shim=False,extra=(),log=None,screen=None,tick=lambda:None):
    tmp=tempfile.mkdtemp(prefix='chrome.',dir=H/'work'); feats=HEAD+(',AcceleratedVideoDecoder' if hw else '')
    args=['/usr/lib/chromium/chromium',*(['--ozone-platform=wayland','--start-fullscreen'] if screen else ['--headless','--enable-gpu','--use-gl=angle','--use-angle=gl-egl']),'--remote-debugging-pipe','--user-data-dir='+tmp,'--no-first-run','--no-default-browser-check','--password-store=basic',
      '--disable-background-networking','--disable-component-update','--disable-sync','--disable-extensions','--mute-audio','--deny-permission-prompts','--host-resolver-rules=MAP * ~NOTFOUND',
      '--window-size=1728,1085','--autoplay-policy=no-user-gesture-required','--enable-logging=stderr','--log-level=1','--vmodule=*v4l2*=1,*video_decoder_pipeline*=1','--enable-features='+feats,*extra,'about:blank']
    env={k:v for k,v in os.environ.items() if k in('PATH','HOME','LANG','XDG_RUNTIME_DIR')}; env.update(screen.env if screen else dict(EGL_PLATFORM='surfaceless'))
    if shim: env.update(LD_PRELOAD=str(H/'bufshim.so'),BUFSHIM_LOG='1')
    a,b=os.pipe(); c,d=os.pipe(); hi=[fcntl.fcntl(f,fcntl.F_DUPFD_CLOEXEC,20) for f in(a,d)]; os.close(a); os.close(d)
    lf=open(log or H/'work/chrome.log','wb'); out=dict(hw=hw,shim=shim,clips=[])
    p=sp.Popen(['/usr/bin/bash','-c','x=$1 y=$2; shift 2; exec "$@" 3<&"$x" 4>&"$y"','b',str(hi[0]),str(hi[1]),*args],pass_fds=hi,stdin=sp.DEVNULL,stdout=lf,stderr=sp.STDOUT,env=env,start_new_session=True)
    for f in hi: os.close(f)
    try:
        q=CDP(b,c); info=q.call('SystemInfo.getInfo',t=25)['gpu']; aux=info.get('auxAttributes',{})
        out.update(gl=aux.get('glRenderer'),sandboxed=aux.get('sandboxed'),decode_profiles=len(info.get('videoDecoding',[])),status={k:v for k,v in info.get('featureStatus',{}).items() if 'video' in k or 'compos' in k})
        for clip in clips:
            clip=Path(clip).resolve(); page=Path(tmp)/'p.html'
            page.write_text(f'<body style="margin:0;background:#000"><video id=v muted autoplay loop style="width:100%;height:100%" src="file://{clip}"></video>')
            t=q.call('Target.createTarget',dict(url='about:blank'))['targetId']; s=q.call('Target.attachToTarget',dict(targetId=t,flatten=True))['sessionId']
            q.ev.clear(); q.call('Media.enable',sid=s); q.call('Page.enable',sid=s); q.call('Page.navigate',dict(url='file://'+str(page)),sid=s)
            js=lambda e:q.call('Runtime.evaluate',dict(expression=e,returnByValue=True),sid=s)['result'].get('value')
            end=time.monotonic()+6
            while time.monotonic()<end and not js('window.v&&v.currentTime>0.3'): time.sleep(.05)
            st='(()=>{const q=v.getVideoPlaybackQuality();return [q.totalVideoFrames,q.droppedVideoFrames,v.currentTime,performance.now(),v.error&&v.error.message]})()'
            x=js(st); t9=time.monotonic()+secs
            while time.monotonic()<t9: tick(); time.sleep(.1)
            y=js(st) or [0]*5; x=x or [0]*5
            props={}
            for e in q.ev:
                if e['method']=='Media.playerPropertiesChanged':
                    for r in e['params']['properties']: props[r['name']]=r['value']
            errs=[json.dumps(e['params'])[:300] for e in q.ev if e['method']=='Media.playerErrorsRaised']
            out['clips'].append(dict(clip=clip.name,decoder=props.get('kVideoDecoderName'),platform=props.get('kIsPlatformVideoDecoder'),frames=y[0]-x[0],dropped=y[1]-x[1],seconds=round((y[3]-x[3])/1000,2),error=y[4],events=errs))
            q.call('Target.closeTarget',dict(targetId=t))
        try: q.call('Browser.close',t=4)
        except Exception: pass
    except Exception as e: out['failed']=f'{type(e).__name__}: {e}'
    finally:
        for sig in (signal.SIGTERM,signal.SIGKILL):
            try: p.wait(3); break
            except sp.TimeoutExpired:
                try: os.killpg(p.pid,sig)
                except ProcessLookupError: pass
        try: os.killpg(p.pid,signal.SIGKILL)
        except (ProcessLookupError,PermissionError): pass
        os.close(b); os.close(c); lf.close(); shutil.rmtree(tmp,ignore_errors=True)
        txt=Path(lf.name).read_text(errors='replace'); out['log']=[l[-220:] for l in txt.splitlines() if re.search(r'v4l2|bufshim|Requesting|video_decoder_pipeline|GPU process exited',l,re.I)][:25]
    return out
if __name__=='__main__':
    a=sys.argv[1:]; hw='--hw' in a; shim='--shim' in a; a=[x for x in a if not x.startswith('--')]; (H/'work').mkdir(exist_ok=True)
    with Display() as d: r=run(a[2:],float(a[1]),hw,shim,screen=d)
    Path(a[0]).write_text(json.dumps(r,indent=1)+'\n'); print(json.dumps(r,indent=1))
