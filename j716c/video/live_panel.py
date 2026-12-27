"""Real windows on the real screen: mpv and Chromium, 4K60 and 1080p60, hardware and software, eight cells of 6.4 seconds.
Run through live-panel.sh. --rehearse does the same on a private invisible screen with software on both sides."""
import json,os,re,shutil,signal,statistics as st,subprocess as sp,sys,tempfile,time,fcntl
from pathlib import Path
H=Path(__file__).resolve().parent; A=sys.argv[1:]; REH='--rehearse' in A
sys.path.insert(0,str(H)); sys.argv=[sys.argv[0],*A]
import live_decode as L, mpv_lab as M
from browser_probe import CDP,Display
L.RES=H/'results'/time.strftime('live-panel-%Y%m%d-%H%M%S'+('-rehearsal' if REH else '')+'.json'); L.BUDGET=95; note,need=L.note,L.need; C=H/'clips'; W=H/'work'; SECS=6.4
CLIP={'4K60':H/'panel/vp9-2160p60.webm','1080p60':H/'panel/av1-1080p60.webm'}   # nine seconds each, so nothing loops inside a cell
TEXT='EYELINUX VIDEO TEST  {n} of 8   {app}, {size}, {side}. Closes by itself in under a minute. To stop it, switch to another workspace.'
class Screen:
    """Goes to an empty workspace, notices when the owner leaves it, and goes back afterwards."""
    def __init__(s):
        s.env={k:os.environ[k] for k in('XDG_RUNTIME_DIR','WAYLAND_DISPLAY','HYPRLAND_INSTANCE_SIGNATURE','DBUS_SESSION_BUS_ADDRESS') if k in os.environ}; s.left=False
        if REH: return
        for l in sp.run(['systemctl','--user','show-environment'],capture_output=True,text=True).stdout.splitlines():
            k,_,v=l.partition('=')
            if k in('WAYLAND_DISPLAY','HYPRLAND_INSTANCE_SIGNATURE'): s.env.setdefault(k,v)
        used={w['id'] for w in s.ask('workspaces')}; s.was=s.ask('activeworkspace')['id']; s.win=(s.ask('activewindow') or {}).get('address'); s.mine=next((i for i in range(10,1,-1) if i not in used),None); need(s.mine,'no empty workspace')
        need(not s.ask('activeworkspace').get('hasfullscreen'),'something is fullscreen, try later'); s.go(f'workspace = "{s.mine}"'); time.sleep(.3); need(s.ask('activeworkspace')['id']==s.mine,'could not open an empty workspace')
    def ask(s,what): return json.loads(sp.run(['hyprctl','-j',what],env={**os.environ,**s.env},capture_output=True,text=True,timeout=5).stdout or 'null')
    def go(s,arg): sp.run(['hyprctl','dispatch','hl.dsp.focus({ '+arg+' })'],env={**os.environ,**s.env},stdout=sp.DEVNULL,timeout=5)
    def check(s):
        if not REH and time.monotonic()-getattr(s,'at',0)>.3:
            s.at=time.monotonic()
            if s.ask('activeworkspace')['id']!=s.mine: s.left=True; raise L.Stop('the owner went to another workspace')
    def back(s):
        if REH or s.left: return True
        s.go(f'workspace = "{s.was}"')
        if s.win and any(c['address']==s.win for c in s.ask('clients')): s.go(f'window = "address:{s.win}"')
        time.sleep(.2); return s.ask('activeworkspace')['id']==s.was
def watch(scr,t0,secs,rows):
    while time.monotonic()<t0+secs: L.guard(); scr.check(); rows.append((round(time.monotonic()-t0,2),int(L.SYS.read_text())/1e6)); time.sleep(.1)
def watts(rows): w=[b for a,b in rows if a>=2.8]; return round(st.mean(w),2) if w else None
def pace(g): return dict(gap_ms=round(st.median(g),2),gap_sd=round(st.pstdev(g),2),gaps_over_25ms=sum(x>25 for x in g),longest_gap_ms=round(max(g),1)) if g else {}
PROPS=['frame-drop-count','decoder-frame-drop-count','mistimed-frame-count','vo-delayed-frame-count']
def mpv(n,size,side,scr,env):
    t0=time.monotonic(); rows=[]; c0=L.cpu(); prog='/usr/bin/mpv' if REH else '/usr/local/bin/mpv'; txt=TEXT.format(n=n,app='mpv',size=size,side=side); stat=W/'mpv-stats.txt'; stat.unlink(missing_ok=True)
    m=M.Mpv([prog,*(['--no-config'] if REH else []),'--no-terminal','--ao=null','--loop-file=inf','--keep-open=no','--title=Eyelinux video test','--osd-level=1','--osd-font-size=26','--osd-msg1='+txt,'--dump-stats='+str(stat),*(['--hwdec=no'] if side=='software' or REH else []),str(CLIP[size])],{**{k:os.environ[k] for k in('PATH','HOME','LANG') if k in os.environ},**env},W/'mpv-panel.log')
    try:
        watch(scr,t0,1.6,rows); a={k:m.get(k) or 0 for k in PROPS}; ta=time.monotonic(); watch(scr,t0,SECS,rows); b={k:m.get(k) or 0 for k in PROPS}; f=[int(l.split()[0])/1e6 for l in stat.read_text().splitlines() if l.endswith('end video-flip')]; f=[x for x in f if x>f[-1]-1000*(time.monotonic()-ta)] if f else f
        note(cell=f'mpv {size} {side}',decoder=m.get('hwdec-current'),output=m.get('current-vo'),W=watts(rows),seconds=round(time.monotonic()-ta,2),**{k:b[k]-a[k] for k in PROPS},fps=m.get('estimated-vf-fps'),screen_hz=m.get('estimated-display-fps'),**pace([y-x for x,y in zip(f,f[1:])]),busy_cores=round((L.cpu()-c0)/(time.monotonic()-t0),2),raw=rows); m('quit')
        try: m.p.wait(3)
        except sp.TimeoutExpired: pass
    finally: m.close()
PAGE='''<title>Eyelinux video test</title><body style="margin:0;background:#000;overflow:hidden"><video id=v muted autoplay loop style="width:100vw;height:100vh" src="file://CLIP"></video><div style="position:fixed;top:12px;left:12px;font:20px sans-serif;color:#fff;background:#000a;padding:6px 12px">TEXT</div>
<script>window.T=[];const f=(now,m)=>{T.push([m.expectedDisplayTime,m.presentedFrames,m.mediaTime]);v.requestVideoFrameCallback(f)};v.requestVideoFrameCallback(f)</script>'''
STATE='(()=>{const q=v.getVideoPlaybackQuality();return JSON.stringify([q.totalVideoFrames,q.droppedVideoFrames,T.length,v.error&&v.error.message])})()'
class Browser:
    def __init__(s,side,env):
        s.tmp=tempfile.mkdtemp(prefix='chrome.',dir=W); (Path(s.tmp)/'p.html').write_text('<title>Eyelinux video test</title><body style="background:#000">'); a,b=os.pipe(); c,d=os.pipe(); hi=[fcntl.fcntl(f,fcntl.F_DUPFD_CLOEXEC,20) for f in(a,d)]; os.close(a); os.close(d); s.lf=open(W/'chrome-panel.log','wb')
        args=['/usr/bin/chromium','--ozone-platform=wayland','--app=file://'+s.tmp+'/p.html','--remote-debugging-pipe','--user-data-dir='+s.tmp,'--no-first-run','--password-store=basic','--disable-background-networking','--disable-component-update','--disable-sync','--autoplay-policy=no-user-gesture-required','--host-resolver-rules=MAP * ~NOTFOUND',*(['--disable-features=AcceleratedVideoDecoder,UseOutOfProcessVideoDecoding'] if side=='software' or REH else [])]
        s.p=sp.Popen(['/usr/bin/bash','-c','x=$1 y=$2; shift 2; exec "$@" 3<&"$x" 4>&"$y"','b',str(hi[0]),str(hi[1]),*args],pass_fds=hi,stdin=sp.DEVNULL,stdout=s.lf,stderr=sp.STDOUT,env={**{k:os.environ[k] for k in('PATH','HOME','LANG') if k in os.environ},**env},start_new_session=True)
        for f in hi: os.close(f)
        s.q=CDP(b,c); s.side=side; e=time.monotonic()+10
        while True:
            t=[x for x in s.q.call('Target.getTargets',t=10)['targetInfos'] if x['type']=='page']
            if t: break
            need(time.monotonic()<e,'the browser window did not open'); time.sleep(.05)
        s.sid=s.q.call('Target.attachToTarget',dict(targetId=t[0]['targetId'],flatten=True))['sessionId']; s.q.call('Media.enable',sid=s.sid); s.q.call('Page.enable',sid=s.sid)
    def js(s,e): return s.q.call('Runtime.evaluate',dict(expression=e,returnByValue=True),sid=s.sid)['result'].get('value')
    def cell(s,n,size,scr):
        t0=time.monotonic(); rows=[]; c0=L.cpu(); pg=Path(s.tmp)/f'{n}.html'; pg.write_text(PAGE.replace('CLIP',str(CLIP[size])).replace('TEXT',TEXT.format(n=n,app='Chromium',size=size,side=s.side))); s.q.ev.clear(); s.q.call('Page.navigate',dict(url='file://'+str(pg)),sid=s.sid)
        watch(scr,t0,1.6,rows); a=json.loads(s.js(STATE)); s.js('T.length=0'); ta=time.monotonic(); watch(scr,t0,SECS,rows); b=json.loads(s.js(STATE)); t=json.loads(s.js('JSON.stringify(T)')); el=time.monotonic()-ta
        gaps=[y[0]-x[0] for x,y in zip(t,t[1:]) if y[1]==x[1]+1]; pr={r['name']:r['value'] for e in s.q.ev if e['method']=='Media.playerPropertiesChanged' for r in e['params']['properties']}
        note(cell=f'Chromium {size} {s.side}',decoder=pr.get('kVideoDecoderName'),in_hardware=pr.get('kIsPlatformVideoDecoder'),W=watts(rows),seconds=round(el,2),frames=b[0]-a[0],dropped=b[1]-a[1],pairs_timed=len(gaps),**pace(gaps),error=b[3],busy_cores=round((L.cpu()-c0)/(time.monotonic()-t0),2),raw=rows)
    def close(s):
        try: s.q.call('Browser.close',t=3)
        except Exception: pass
        for sig in(signal.SIGTERM,signal.SIGKILL):
            try: s.p.wait(3); break
            except sp.TimeoutExpired:
                try: os.killpg(s.p.pid,sig)
                except ProcessLookupError: pass
        try: os.killpg(s.p.pid,signal.SIGKILL)
        except (ProcessLookupError,PermissionError): pass
        s.lf.close(); shutil.rmtree(s.tmp,ignore_errors=True)
def main():
    os.umask(0o077); W.mkdir(exist_ok=True); ok=True; scr=None; L.panel=L.PANEL.read_text()
    for s in(signal.SIGINT,signal.SIGTERM,signal.SIGHUP): signal.signal(s,signal.default_int_handler)
    priv=Display() if REH else None
    try:
        need(REH or Path('/dev/video-dec0').exists() and Path('/usr/local/bin/mpv').exists(),'run apply.sh first'); L.guard(); c=L.cpu(); time.sleep(1); need(REH or L.cpu()-c<.8,'the machine is busy, so watts would mean nothing. Nothing was opened')
        if priv: priv.__enter__()
        scr=Screen(); env=dict(priv.env) if REH else scr.env; shown=time.monotonic()
        for n,(size,side) in enumerate([('4K60','software'),('4K60','hardware'),('1080p60','hardware'),('1080p60','software')],1): mpv(n,size,side,scr,env)
        n=5
        for side,sizes in(('hardware',('1080p60','4K60')),('software',('4K60','1080p60'))):
            b=Browser(side,env)
            try:
                for z in sizes: b.cell(n,z,scr); n+=1
            finally: b.close()
        L.R['complete']=True; L.R['on_screen_seconds']=round(time.monotonic()-shown,1)
    except (L.Stop,KeyboardInterrupt,Exception) as e: L.R['stopped']=f'{type(e).__name__}: {e}'; note(stopped=L.R['stopped'])
    finally:
        if scr: ok=scr.back()
        if priv: priv.__exit__()
        L.R['returned']=ok; L.save()
    print('\n'+f"{'':32}{'watts':>7}{'dropped':>9}{'busy cores':>12}{'gap ms':>8}{'spread':>8}{'late':>6}   decoder")
    for x in L.R['steps']:
        if 'cell' in x: print(f"{x['cell']:32}{x['W'] or 0:7.2f}{x.get('dropped',x.get('frame-drop-count',0)+x.get('decoder-frame-drop-count',0)):9}{x['busy_cores']:12.2f}{x.get('gap_ms') or 0:8.1f}{x.get('gap_sd') or 0:8.1f}{x.get('gaps_over_25ms') or 0:6}   {x['decoder']}")
    print('On screen for',L.R.get('on_screen_seconds'),'s.  Back where you were:',ok,'  Stopped:',L.R.get('stopped','no')); print('Saved',L.RES); return 0 if L.R.get('complete') and ok else 1
if __name__=='__main__': sys.exit(main())
