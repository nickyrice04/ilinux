"""Feeds the hardware video decoder damaged and awkward video and pulls programs away from it, then checks that it still works and
that the desktop kept answering. Run through live-fault.sh. --rehearse uses a stand-in and software, needs no root and no device."""
import hashlib,json,os,re,signal,socket,subprocess as sp,sys,threading,time
from pathlib import Path
H=Path(__file__).resolve().parent; A=sys.argv[1:]; REH='--rehearse' in A; ORD='--ordinary' in A; PLY='--player' in A   # --ordinary: good clips only, nothing is made to fail
sys.path.insert(0,str(H)); sys.argv=[sys.argv[0],*A]
import live_decode as L, browser_lab as B, mpv_lab as M
from browser_probe import Display
PINS=json.loads((H/'pins-fault.json').read_text()); Q=H/'faults'; C=H/'clips'; REF=H/'browser-pictures.json'   # small software pictures, made by the first --rehearse
L.RES=H/'results'/time.strftime(('live-ordinary' if ORD else 'live-fault')+'-%Y%m%d-%H%M%S'+('-rehearsal' if REH else '')+'.json'); L.BUDGET=212 if ORD else 300
note,need=L.note,L.need
class Desktop(threading.Thread):
    """Asks the desktop for its version four times a second. A frozen desktop does not answer."""
    def __init__(s): super().__init__(daemon=True); s.worst=0; s.n=s.slow=0; s.on=True; r=Path(os.environ['XDG_RUNTIME_DIR'])/'hypr'; s.path=max(r.glob('*/.socket.sock'),key=lambda p:p.stat().st_mtime,default=None)
    def run(s):
        while s.on and s.path:
            t=time.monotonic()
            try:
                with socket.socket(socket.AF_UNIX) as c: c.settimeout(5); c.connect(str(s.path)); c.sendall(b'j/version'); c.recv(100)
            except OSError: pass
            d=(time.monotonic()-t)*1000; s.worst=max(s.worst,d); s.slow+=d>100; s.n+=1; time.sleep(.25)
def driver():
    code=(H/'fault_bind.py').read_text(); d=L.Driver.__new__(L.Driver); blob=(H/'fw/avd-fw-v5-t2.bin').read_bytes()
    cmd=[sys.executable,'-IB',str(H/'stub_bind.py'),L.INJ] if REH else ['/usr/bin/sudo','-n','/usr/bin/python3','-I','-S','-B','-c',code,*(['strict'] if ORD else [])]
    d.buf=b''; d.why=None; d.done=None; d.bound=False; d.p=sp.Popen(cmd,stdin=sp.PIPE,stdout=sp.PIPE,start_new_session=True); L.D=d; d.p.stdin.write(blob); d.p.stdin.flush(); end=time.monotonic()+20
    while not d.bound: need(time.monotonic()<end,'the driver did not bind within 20 s'); d.read(.1); need(not d.why,d.why)
    need(REH or all(os.access(p,os.R_OK|os.W_OK) for p in('/dev/video-dec0','/dev/media-dec0')) or wait_access(),'no access to the decoder')
def wait_access():
    e=time.monotonic()+3
    while time.monotonic()<e:
        if all(os.access(p,os.R_OK|os.W_OK) for p in('/dev/video-dec0','/dev/media-dec0')): return True
        time.sleep(.1)
def kernel_lines(): return [x['driver']['kernel'] for x in L.R['steps'] if 'driver' in x and 'kernel' in x['driver']]
def healthy(after):
    a=L.exact('h264-1080p60',C/'h264-1080p60.mp4','h264',False,60); b=L.exact('vp9-1080p60',C/'vp9-1080p60.webm','vp9',False,60); note(healthy=bool(a and b),after=after); need(a and b,'the decoder no longer gives right pictures after: '+after)
REST=re.compile(r'decoder resting after repeated resets, new frames fail for up to (\d+) s')
def resting():
    """The driver allows two resets a minute. After a third failure it refuses all video until that minute is over (avd-queue.c). Seconds left."""
    m=[(x['t'],int(REST.search(x['driver']['kernel'])[1])) for x in L.R['steps'] if 'driver' in x and REST.search(x['driver'].get('kernel',''))]
    return max(0,m[-1][0]+m[-1][1]-(time.monotonic()-L.T0)) if m and m[-1][0]>resting.seen else 0
resting.seen=-1
def settle(d,after):
    """While the decoder rests, mpv has to play in software with the right picture. Afterwards the decoder has to come back by itself."""
    wait(.4); left=3 if REH else resting()
    if left:
        r=M.tour(C/'h264-1080p60.mp4',d,opts=MC,program=wrapper(),tick=L.guard); q=kept(REFM).get('h264-1080p60.mp4') or []; off=[[0,0] if a['sum']==b['sum'] else far(a['coarse'],b['coarse']) for a,b in zip(r.pop('looks'),q)]
        note(mpv='while the decoder rests',after=after,seconds_left=round(left),off_by=off,**r); expect(r.get('decoder')=='no' and not r.get('failed') and r.get('resumed') and (r.get('dropped') or 0)<=3 and len(off)==2 and all(o and o[0]<.5 for o in off),f'mpv while the decoder rests: {r} {off}')
        wait((1 if REH else resting())+1.5); resting.seen=time.monotonic()-L.T0
    healthy(after)
def bystander(d):
    """A good video in mpv while another program's damaged one makes the driver reset the decoder."""
    r=M.play(C/'hevc-2160p60.mp4',d,opts=MC,program=wrapper(),tick=L.guard,secs=3,on_play=lambda _:damaged('cut-h264.ts','h264')); note(mpv='a good video while another program breaks the decoder',**r); expect(not r.get('failed') and (r.get('fps') or 0)>50,f'the good video did not go on: {r}')
def damaged(f,codec):
    n=len(kernel_lines()); cmd,env=L.ffmpeg(Q/f,True,codec,([],['-f','null']),['-']); cmd=[x for x in cmd if x!='-xerror']; x=L.watch(cmd,env,20); note(damaged=f,ended=x.get('ok'),seconds=x.get('wall'),complaints=len(x.get('why','').splitlines()),kernel=kernel_lines()[n:][:6],why='' if x.get('ok') else x['why'][-200:]); need(x.get('why')!='timed out','ffmpeg hung on '+f)
def pulled():
    """Kill one program in the middle of decoding; stop another for three seconds while a third must keep going."""
    def start(f,codec): cmd,env=L.ffmpeg(C/f,True,codec,(['-stream_loop','-1','-readrate','1'],['-t','20','-f','null']),['-']); return sp.Popen(cmd,env=env,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
    ps=[]
    try:
        p=start('vp9-2160p60.webm','vp9'); ps.append(p); wait(1.5); need(p.poll() is None,'ffmpeg ended early'); p.kill(); p.wait(8); note(killed='ffmpeg in the middle of 4K60 VP9'); healthy('a killed program')
        p=start('h264-2160p60.mp4','h264'); ps.append(p); wait(1.2); need(p.poll() is None,'ffmpeg ended early'); p.send_signal(signal.SIGSTOP); wait(.5); healthy('another program that stopped responding'); wait(1); p.send_signal(signal.SIGCONT); wait(.5); note(stopped='ffmpeg, then continued',alive=p.poll() is None); p.kill(); p.wait(8)
    finally:
        for p in ps:
            if p.poll() is None: p.send_signal(signal.SIGCONT); p.kill(); p.wait(8)
def wait(s):
    e=time.monotonic()+s
    while time.monotonic()<e: L.guard(); time.sleep(.05)
WRONG=[]; REFM=H/'mpv-pictures.json'
def expect(ok,what):
    if not ok: WRONG.append(what); note(WRONG=what)
def kept(p): return json.loads(p.read_text()) if p.exists() else {}
def far(a,b): return [round(sum(abs(x-y) for x,y in zip(a,b))/len(a),2),max(abs(x-y) for x,y in zip(a,b))] if a and b and len(a)==len(b) else None
def wrapper(fake=None):
    """The mpv that gets installed, with the driver from this folder. fake: on the stand-in decoder, in a /dev of its own."""
    w=H/'work/mpv'; w.write_text((H/'install/mpv').read_text().replace('/usr/local/lib/eyelinux-video/dri',str(H/'va'))); w.chmod(0o755)
    if fake is None: return str(w)
    f=H/'work/mpv-fake'; f.write_text('#!/bin/sh\nexec bwrap --bind / / --dev /dev --dev-bind /dev/dri/renderD128 /dev/dri/renderD128 --dev-bind /dev/udmabuf /dev/udmabuf --symlink /dev/null /dev/video-dec0 --symlink /dev/null /dev/media-dec0 -- env LD_PRELOAD='+str(H/'work/fakedec.so')+' '+fake+' '+str(w)+' "$@"\n'); f.chmod(0o755); return str(f)
MC=['--include='+str(H/'install/mpv.conf')]
MPV=[(C/'h264-1080p60.mp4',1),(C/'hevc-2160p60.mp4',1),(C/'hevc10-1080p60.mp4',1),(C/'vp9-2160p60.webm',1),(C/'vp9p2-1080p60.webm',1),(C/'av1-1080p60.webm',1),(C/'av1p10-1080p60.webm',1),(Q/'grain-1080p60.webm',0)]   # 1: must run in hardware, 0: must not
def mpv_tours(d):
    """Every kind of video in mpv: play, pause, go on, jump forward and back. The screen must be the same as in software."""
    ref=kept(REFM); w=wrapper()
    for f,hw in MPV:
        r=M.tour(f,d,opts=MC,program=w,tick=L.guard); looks=r.pop('looks'); n=f.name
        if REH and n not in ref and len(looks)==2: ref[n]=looks; REFM.write_text(json.dumps(ref)+'\n')
        q=ref.get(n) or []; off=[[0,0] if a['sum']==b['sum'] else far(a['coarse'],b['coarse']) for a,b in zip(looks,q)]; want='vaapi' if hw and not REH else 'no'
        note(mpv='play, pause, go on, two jumps',off_by=off,**r); expect(not r.get('failed') and r.get('paused') and r.get('resumed'),f'mpv {n}: {r.get("failed") or "pausing or going on"}'); expect(r.get('decoder')==want,f'mpv {n}: decoder {r.get("decoder")} instead of {want}'); expect(len(off)==2 and all(o and o[0]<.5 for o in off),f'mpv {n}: picture not as in software {off}'); expect((r.get('dropped') or 0)<=3,f'mpv {n}: dropped {r.get("dropped")}')
def mpv_damaged(d):
    for f in('bad-h264.mp4','bad-av1.webm','bad-hevc.mp4','cut-vp9.webm'): note(mpv='damaged '+f,**M.play(Q/f,d,opts=MC,program=wrapper(),tick=L.guard,secs=2.5))
def confined(root):
    for _ in range(8):   # a process that is just starting or ending cannot be read for a moment
        x=B.confinement(root); free=[p for p in x if p['seccomp']==0]; dec=[p for p in x if p.get('plain_zygote') and p['seccomp']==2]
        if dec and all(isinstance(p['video_nodes'],list) for p in free): break
        L.guard(); time.sleep(.1)
    note(browser_processes=x,decoder_process_sandboxed=bool(dec),nodes_in_unsandboxed=[p for p in x if p['seccomp']==0 and p.get('video_nodes')],library_in_pages=any(p['library'] is True for p in x if p['type']=='renderer'))
    expect(dec,'Chromium: no locked-down decoder process'); expect(not any(isinstance(p['video_nodes'],list) and p['video_nodes'] for p in free),'Chromium: a process without a sandbox has the decoder open'); expect(all(isinstance(p['video_nodes'],list) for p in free),'Chromium: could not read what a process without a sandbox has open'); expect(not any(p['library'] is True for p in x if p['type']=='renderer'),'Chromium: our library is in a page')
def kill_decoder(root):
    if not hasattr(kill_decoder,'armed'): return
    n=0
    for p in B.confinement(root):
        if p.get('plain_zygote') and p['seccomp']==2 and (REH or p.get('video_nodes')):
            try: os.kill(p['pid'],signal.SIGKILL); n+=1
            except ProcessLookupError: pass
    note(killed='the browser decoder process',count=n)
first=[True]
def play(root):
    if first[0]: first[0]=False; confined(root)
tidy=lambda r:{k:v for k,v in r.items() if k not in('processes','log','pages')}
WEB=[(C/'h264-1080p60.mp4',1),(C/'vp9-2160p60.webm',1),(C/'av1-2160p60.webm',1),(C/'vp9p2-1080p60.webm',0),(C/'av1p10-1080p60.webm',0),(Q/'grain-1080p60.webm',0),(C/'hevc-2160p60.mp4',None)]   # None: does not play in this Chromium, today or later
def judge(p,hw,ref,where,pictures=True,dropped=5):
    """One clip in Chromium against what must happen: right decoder, no error, pausing, going on, and three pictures as in software."""
    t=p.pop('tour',None) or {}; n=p['clips'][0]; pics=t.pop('pictures',[]); v=p['videos'][0] if p['videos'] else {}; off=[far(a,b) for a,b in zip(pics,ref.get(n) or [])]; note(browser=where,off_by=off,trip=t,**{k:x for k,x in p.items() if k!='still'}); e=f'{where}, Chromium {n}: '
    if hw is None: expect(v.get('error') and 'NO_SUPPORTED_STREAMS' in v['error'] and not p['hardware_streams_started'],e+'should be refused as today'); return pics
    expect(p['platform']==['true' if hw else 'false'],e+f'decoder {p["decoders"]}'); expect(not v.get('error') and not t.get('error') and v.get('frames',0)>20,e+f'error {v.get("error") or t.get("error")}, frames {v.get("frames")}'); expect(t.get('paused') and t.get('resumed'),e+'pausing or going on'); expect(v.get('dropped',99)<=dropped,e+f'dropped {v.get("dropped")}')
    if pictures: expect(len(off)==3 and all(o and o[0]<.5 for o in off),e+f'picture not as in software {off}')
    return pics
def web_tours(d):
    ref=kept(REF); r=B.run([[str(f)] for f,_ in WEB]+[['call:VP9'],['call:H264']],.9,True,d,devices=not REH,tick=L.guard,on_play=play,tour=True); expect(not r.get('failed'),f'Chromium: {r.get("failed")}'); expect(len(r['pages'])==len(WEB)+2,'Chromium did not show every page')
    for p,(f,hw) in zip(r['pages'],WEB):
        pics=judge(p,hw and not REH,ref,'every kind of video')
        if REH and hw is not None and f.name not in ref and len(pics)==3: ref[f.name]=pics; REF.write_text(json.dumps(ref)+'\n')
    for p in r['pages'][len(WEB):]: c=p.get('call') or {}; note(browser='video call',**{k:v for k,v in p.items() if k not in('still','tour')}); expect(c.get('decoded',0)>12 and not c.get('freezes') and (REH or p['hardware_streams_started']),f'{p["clips"][0]}: {c}')
    note(browser_run='every kind of video',log=r['log'],**tidy(r)); L.guard()
def standin(d):
    """Rehearsal only: each repair tried on a stand-in for the decoder (fakedec.c), with the parts that get installed."""
    W=H/'work'; sp.run(['cc','-O2','-w','-fPIC','-shared','-o',str(W/'fakedec.so'),str(H/'fakedec.c')],check=True); ref=kept(REF); c=lambda *n:[[str(C/x)] for x in n]
    pick=[x for x in WEB if '2160' not in x[0].name or 'hevc' in x[0].name]; r=B.run([[str(f)] for f,_ in pick],.6,True,d,tick=L.guard,tour=True,fake={})
    for p,(f,hw) in zip(r['pages'],pick): judge(p,hw,ref,'stand-in',pictures=not hw)
    s=r.get('library_said',{}); note(standin='what the library refused',said=s,failed=r.get('failed')); expect(s.get('more than 8 bits',0)>=2 and s.get('film grain',0)>=1 and len(r['pages'])==len(pick),f'the library should have refused three streams: {s}')
    r=B.run(c('h264-1080p60.mp4','vp9-1080p60.webm','av1-1080p60.webm'),.6,True,d,tick=L.guard,tour=True,fake=dict(FAKE_FAIL='0'))
    for p in r['pages']: judge(p,0,ref,'stand-in, first frame fails',pictures=p['clips'][0] in ref)
    expect(r.get('library_said',{}).get('a frame failed',0)>=3 and len(r['pages'])==3,'the library should have reported three failed frames')
    r=B.run(c('h264-1080p60.mp4'),2.2,True,d,tick=L.guard,fake=dict(FAKE_FAIL='90')); v=(r['pages'] or [dict(videos=[{}])])[0]['videos'][0]; note(browser='stand-in, frame 90 fails',video=v); expect(v.get('error') and 'DECODE' in v['error'],'a failure in the middle should stop the video with an error')
    for f in('h264-1080p60.mp4','hevc-2160p60.mp4','vp9p2-1080p60.webm','av1-1080p60.webm'): r=M.tour(C/f,d,opts=MC,program=wrapper(''),tick=L.guard,secs=.3,frames=()); note(mpv='stand-in',**r); expect(r.get('decoder')=='vaapi' and not r.get('failed'),f'stand-in, mpv {f}: {r}')
    g=Q/'grain-1080p60.webm'; r=M.tour(g,d,opts=MC,program=wrapper(''),tick=L.guard,secs=.3); k=r.pop('looks'); same=[a['sum']==b['sum'] for a,b in zip(k,kept(REFM).get(g.name) or [])]; note(mpv='stand-in',same_as_software=same,**r); expect(r.get('decoder')=='no' and same==[True,True],f'stand-in, mpv film grain: {r} {same}')
    for f in('h264-1080p60.mp4','hevc-1080p60.mp4','vp9-1080p60.webm','av1-1080p60.webm'): r=M.tour(C/f,d,opts=MC,program=wrapper('FAKE_FAIL=60'),tick=L.guard,secs=1.8,frames=()); note(mpv='stand-in, frame 60 fails',**r); expect(r.get('decoder')=='no' and not r.get('failed') and r.get('resumed'),f'stand-in, mpv {f} did not change to software: {r}')
def browser(d):
    r=B.run([[str(Q/'tiny-h264.mp4')],[str(Q/'wide-h264.mp4')]],1.8,True,d,devices=not REH,tick=L.guard,on_play=play)
    for p in r['pages']: note(browser='odd sizes',**p)
    note(browser_run='odd sizes',log=r['log'],**tidy(r)); L.guard()
    r=B.run([[str(C/x) for x in('h264-1080p60.mp4','vp9-1080p60.webm','av1-1080p60.webm','vp9-2160p60.webm')]],3,True,d,devices=not REH,tick=L.guard,grid=2)
    for p in r['pages']: note(browser='four at once',**p)
    note(browser_run='four at once',log=r['log'],**tidy(r)); L.guard()
    bad=('bad-h264.mp4','bad-vp9.webm','bad-av1.webm','cut-vp9.webm'); r=B.run([[str(x)] for f in bad for x in(Q/f,C/'h264-1080p60.mp4')],2,True,d,devices=not REH,tick=L.guard)
    for i,p in enumerate(r['pages']): note(browser='a good clip afterwards' if i%2 else 'damaged',**p)
    note(browser_run='damaged clips',log=r['log'][:30],**tidy(r)); L.guard()
    kill_decoder.armed=1; r=B.run([[str(C/'vp9-1080p60.webm')],[str(C/'h264-1080p60.mp4')]],2.5,True,d,devices=not REH,tick=L.guard,on_play=lambda root:(kill_decoder(root),delattr(kill_decoder,'armed')) if hasattr(kill_decoder,'armed') else None)
    for i,p in enumerate(r['pages']): note(browser='its decoder process was killed' if i==0 else 'a good clip afterwards',**p)
    note(browser_run='killed decoder process',log=r['log'][:12],**tidy(r))
def main():
    os.umask(0o077); need(os.geteuid()!=0,'run as the desktop user'); need(L.R['kernel'] in('7.3.0-1-58-ARCH','7.3.0-1-100-eye1-ARCH'),'not written for this kernel'); ok=True; desk=Desktop()
    for n,h in PINS['files'].items(): need(hashlib.sha256((H/n).read_bytes()).hexdigest()==h,n+' changed since it was reviewed')
    L.panel=L.PANEL.read_text()
    for s in(signal.SIGINT,signal.SIGTERM,signal.SIGHUP): signal.signal(s,signal.default_int_handler)
    try:
        L.R['player_only']=PLY; L.guard(); desk.start(); driver(); healthy('start')
        bad=(('cut-h264.ts','h264'),('cut-vp9.webm','vp9'),('bad-h264.mp4','h264'),('bad-hevc.mp4','hevc'),('bad-vp9.webm','vp9'),('bad-av1.webm','av1'))
        with Display() as d:
            if ORD: mpv_tours(d); healthy('mpv'); PLY or web_tours(d)
            else:
                for f,c in bad: damaged(f,c)
                settle(d,'damaged clips')
                for f,c in bad[-2:]: damaged(f,c)
                bystander(d); settle(d,'damaged clips beside a good one'); mpv_damaged(d); settle(d,'damaged clips in mpv'); pulled(); PLY or browser(d)
            if ORD and REH and not PLY: standin(d)
        healthy('everything'); L.R['complete']=True
    except (L.Stop,KeyboardInterrupt,Exception) as e: L.R['stopped']=f'{type(e).__name__}: {e}'; note(stopped=L.R['stopped'])
    finally:
        if L.D: ok=L.D.close()
        if ORD and not REH: expect(not [k for k in kernel_lines() if 'using open-queue transport' not in k and not k.endswith('booting hw version: 40020')],'the decoder driver complained, see the kernel lines')
        L.R['wrong']=WRONG
        desk.on=False; L.R['desktop']=dict(asked=desk.n,worst_ms=round(desk.worst,1),slower_than_100ms=desk.slow); L.R['restored']=ok; L.R['seconds']=round(time.monotonic()-L.T0,1); L.save()
    print('\nDesktop answered',desk.n,'times, slowest',round(desk.worst,1),'ms'); print('Wrong:',*(WRONG+([] if L.R.get('complete') else ['the test did not finish']) or ['nothing']),sep='\n   '); print('Restored:',ok,'  Stopped:',L.R.get('stopped','no'),'  Seconds:',L.R['seconds']); print('Saved',L.RES); return 0 if L.R.get('complete') and ok and not WRONG else 1
if __name__=='__main__': sys.exit(main())
