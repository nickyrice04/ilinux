"""Private mpv on the invisible screen. play() returns which decoder and output ran, drops, and optionally a picture of one frame."""
import hashlib,json,os,re,shutil,signal,socket,subprocess as sp,tempfile,time
from pathlib import Path
H=Path(__file__).resolve().parent; W=H/'work'
class Mpv:
    def __init__(s,cmd,env,log): 
        s.d=Path(tempfile.mkdtemp(prefix='m.',dir=W)); s.sock=s.d/'s'; s.n=0; s.buf=b''; s.log=open(log,'wb')
        s.p=sp.Popen([*cmd,'--input-ipc-server='+str(s.sock)],env=env,stdin=sp.DEVNULL,stdout=s.log,stderr=sp.STDOUT,start_new_session=True); e=time.monotonic()+8
        while True:
            try: s.c=socket.socket(socket.AF_UNIX); s.c.connect(str(s.sock)); s.c.settimeout(.1); break
            except OSError:
                if time.monotonic()>e or s.p.poll() is not None: s.close(); raise RuntimeError('mpv did not start')
                time.sleep(.05)
    def __call__(s,*a,t=5):
        s.n+=1; s.c.sendall(json.dumps(dict(command=list(a),request_id=s.n)).encode()+b'\n'); e=time.monotonic()+t
        while time.monotonic()<e:
            while b'\n' in s.buf:
                l,s.buf=s.buf.split(b'\n',1); x=json.loads(l)
                if x.get('request_id')==s.n and 'error' in x: return x.get('data') if x['error']=='success' else None
            try:
                d=s.c.recv(65536)
                if not d: raise RuntimeError('mpv closed')
                s.buf+=d
            except TimeoutError: pass
        raise TimeoutError(str(a))
    def get(s,k): return s('get_property',k)
    def close(s):
        for sig in(signal.SIGTERM,signal.SIGKILL):
            if s.p.poll() is None:
                try: os.killpg(s.p.pid,sig); s.p.wait(3)
                except (ProcessLookupError,sp.TimeoutExpired): pass
        s.log.close(); shutil.rmtree(s.d,ignore_errors=True)
def alike(a,b):
    """How close two pictures are, in dB: 99 is identical, over 45 no eye can tell, the wrong frame gives about 20."""
    if not a.get('png') or not b.get('png') or abs(a['at']-b['at'])>.004: return None
    e=sp.run(['ffmpeg','-v','info','-i',a['png'],'-i',b['png'],'-lavfi','psnr','-f','null','-'],stdin=sp.DEVNULL,capture_output=True,text=True).stderr; m=re.search(r'average:(\S+)',e); return None if not m else 99.0 if m[1]=='inf' else round(float(m[1]),1)
def look(png):
    """Checksum of a picture and a coarse copy of it (64 by 36 points), to compare with one kept from another run."""
    d=sp.run(['ffmpeg','-v','error','-i',str(png),'-f','rawvideo','-pix_fmt','rgb24','-'],stdin=sp.DEVNULL,capture_output=True).stdout; head=Path(png).read_bytes()[16:24]; w,h=int.from_bytes(head[:4],'big'),int.from_bytes(head[4:],'big')
    return dict(sum=hashlib.sha256(d).hexdigest(),coarse=[d[((y*h//36+h//72)*w+x*w//64+w//128)*3+c] for y in range(36) for x in range(64) for c in range(3)])
def tour(clip,screen,opts=(),env=None,frames=(90,20),program='/usr/bin/mpv',tick=lambda:None,secs=.8):
    """Play, pause, go on, then jump forward and back to exact frames and look at the screen each time."""
    e={k:v for k,v in os.environ.items() if k in('PATH','HOME','LANG')}; e.update(screen.env,**(env or {})); out=dict(clip=Path(clip).name,looks=[])
    m=Mpv([program,'--no-config','--ao=null','--no-osc','--osd-level=0','--msg-level=all=v','--fs','--force-window=immediate','--idle=no','--loop-file=inf','--screenshot-high-bit-depth=no','--screenshot-png-compression=1','--screenshot-png-filter=0',*opts,str(clip)],e,W/'mpv.log')
    def wait(s):
        t=time.monotonic()+s
        while time.monotonic()<t: tick(); time.sleep(.02)
    def until(f,s,why):
        t=time.monotonic()+s
        while not f():
            if time.monotonic()>t: raise TimeoutError(why)
            tick(); time.sleep(.02)
    try:
        until(lambda:(m.get('time-pos') or 0)>.05,8,'it never started'); a={k:m.get(k) or 0 for k in('frame-drop-count','decoder-frame-drop-count')}; wait(secs); out['dropped']=sum((m.get(k) or 0)-a[k] for k in a)
        m('set_property','pause',True); wait(.1); p=m.get('time-pos'); wait(.25); out['paused']=m.get('time-pos')==p; m('set_property','pause',False); wait(.4); out['resumed']=m.get('time-pos')!=p; m('set_property','pause',True)
        for f in frames:
            goal=f/60; m('seek',goal,'absolute+exact'); until(lambda:not m.get('seeking') and abs((m.get('time-pos') or -1)-goal)<.012,4,f'the jump to frame {f} did not arrive'); wait(.2); png=W/'tour.png'; png.unlink(missing_ok=True); m('screenshot-to-file',str(png),'window',t=8); out['looks'].append(look(png))
        out['decoder']=m.get('hwdec-current'); m('quit')
        try: m.p.wait(3)
        except sp.TimeoutExpired: out['quit']='slow'
    except Exception as x: out['failed']=f'{type(x).__name__}: {x}'
    finally: m.close()
    return out
PROPS=['hwdec-current','current-vo','frame-drop-count','decoder-frame-drop-count','mistimed-frame-count','vo-delayed-frame-count','estimated-vf-fps','estimated-display-fps','container-fps','time-pos']
def play(clip,screen,opts=(),env=None,secs=0,frame=None,program='/usr/bin/mpv',tick=lambda:None,log=None,on_play=None):
    e={k:v for k,v in os.environ.items() if k in('PATH','HOME','LANG')}; e.update(screen.env,**(env or {})); log=log or W/'mpv.log'
    still=['--pause','--start=0','--screenshot-high-bit-depth=no','--screenshot-png-compression=1','--screenshot-png-filter=0'] if frame is not None else ['--loop-file=inf']
    m=Mpv([program,'--no-config','--ao=null','--no-osc','--osd-level=0','--msg-level=all=v','--fs','--force-window=immediate','--idle=no',*still,*opts,str(clip)],e,log); out=dict(clip=Path(clip).name)
    try:
        end=time.monotonic()+8
        while time.monotonic()<end and m.get('time-pos') is None: tick(); time.sleep(.05)
        if frame is not None:
            end=time.monotonic()+4
            while time.monotonic()<end and not(m.get('osd-width') and m.get('vo-configured')): tick(); time.sleep(.03)
            goal=frame/(m.get('container-fps') or 60)-.004; end=time.monotonic()+6
            while (old:=m.get('time-pos') or 0)<goal:
                m('frame-step'); again=time.monotonic()+.6          # a step asked for before the first picture is up gets lost
                while m.get('time-pos')==old and time.monotonic()<again: tick(); time.sleep(.01)
                if time.monotonic()>end: raise TimeoutError(f'frame {frame} never came')
            time.sleep(.25); png=W/f"{out['clip']}.{hashlib.sha256(' '.join(opts).encode()).hexdigest()[:6]}.{frame}.png"; png.unlink(missing_ok=True); out['at']=m.get('time-pos'); m('screenshot-to-file',str(png),'window',t=8)
            if png.exists(): out['png']=str(png)
        else:
            time.sleep(1); a={k:m.get(k) for k in PROPS}
            if on_play: on_play(m.p.pid)
            t=time.monotonic()
            while time.monotonic()<t+secs: tick(); time.sleep(.1)
            b={k:m.get(k) for k in PROPS}; out['during']={k:(b[k] or 0)-(a[k] or 0) for k in PROPS if 'count' in k}; out['fps']=b['estimated-vf-fps']; out['display_fps']=b['estimated-display-fps']
        out.update({k:m.get(k) for k in('hwdec-current','current-vo')}); m('quit')
        try: m.p.wait(3)
        except sp.TimeoutExpired: out['quit']='slow'
    except Exception as x: out['failed']=f'{type(x).__name__}: {x}'
    finally: m.close()
    return out
