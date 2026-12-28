"""Two hidden films on the video decoder, one step of the sleep test, then the same films and the decoder again. Run through decoder-sleep.sh."""
import json,os,signal,subprocess as sp,sys,time
from pathlib import Path
H=Path(__file__).resolve().parent; sys.path.insert(0,str(H)); STEP=sys.argv[1]; REH=STEP=='--rehearse'
import live_decode as L, mpv_lab as M
from browser_probe import Display
SLEEP=H.parent/'sleepkernel/sleep/live-sleep.sh'; C=H/'clips'; L.BUDGET=600; WRONG=[]
L.RES=H/'results'/time.strftime('decoder-sleep-%Y%m%d-%H%M%S-'+STEP.strip('-')+'.json'); note=L.note
def expect(ok,what):
    if not ok: WRONG.append(what); note(WRONG=what)
def film(name,screen,n):
    e={k:v for k,v in os.environ.items() if k in('PATH','HOME','LANG')}; e.update(screen.env)
    return M.Mpv(['/usr/bin/mpv' if REH else '/usr/local/bin/mpv','--no-config','--ao=null','--no-osc','--osd-level=0','--msg-level=all=v','--fs','--force-window=immediate','--loop-file=inf',
        *(['--hwdec=no'] if REH else ['--include='+str(H/'install/mpv.conf')]),str(C/name)],e,H/f'work/sleep-{n}.log')
def runs(m,what,secs=1.5):
    """Playing on, on the right decoder, without dropping."""
    drops=lambda:sum(m.get(k) or 0 for k in('frame-drop-count','decoder-frame-drop-count'))
    a,d=m.get('time-pos'),drops(); time.sleep(secs); b,dec,late=m.get('time-pos'),m.get('hwdec-current'),drops()-d; note(film=what,at=[a,b],decoder=dec,dropped=late,fps=m.get('estimated-vf-fps'))
    expect(a is not None and b is not None and a!=b,what+': stands still'); expect(dec==('no' if REH else 'vaapi'),f'{what}: decoder {dec}'); expect(late<=5,f'{what}: {late} pictures dropped')
def right(when): expect(all([L.exact('h264-1080p60',C/'h264-1080p60.mp4','h264',False,60),L.exact('vp9-1080p60',C/'vp9-1080p60.webm','vp9',False,60)]),'wrong pictures '+when)
def said(since): return [l for l in sp.run(['journalctl','-k','-q','-b','-o','cat','--since',f'@{since:.0f}'],capture_output=True,text=True).stdout.splitlines() if '2309080000.avd' in l or '2309020000.iommu' in l]
def main():
    os.umask(0o077); L.panel=L.PANEL.read_text(); start=time.time(); code=None
    if not REH: L.need((L.DEV/'driver').is_symlink() and os.path.exists('/dev/video-dec0'),'the decoder is off, ./apply.sh first')
    films=[]
    try:
        L.guard(); right('before')
        with Display() as d:
            try:
                a=film('hevc-2160p60.mp4',d,1); films.append(a); b=film('vp9-1080p60.webm',d,2); films.append(b); time.sleep(1.5); runs(a,'playing film, before'); b('set_property','pause',True); time.sleep(.3); p=b.get('time-pos')
                if not WRONG:
                    if REH: time.sleep(2)
                    else:
                        r=sp.run(['sudo','-n',str(SLEEP),STEP],stdin=sp.DEVNULL,capture_output=True,text=True); code=r.returncode; t=r.stdout; note(sleep=STEP,code=code)
                        try: x=json.loads(t[t.index('{'):]); note(result=x['result'],stop=x['stop'],look=x['look'],asleep_s=x['asleep_s'])
                        except ValueError: x=dict(result=t.strip()[-300:]+r.stderr[-300:])
                        expect(x['result'] in('PASS','LOOK'),f"the sleep test says {x['result']}")
                    L.panel=L.PANEL.read_text(); runs(a,'playing film, after'); expect(b.get('time-pos')==p,'the paused film moved'); b('set_property','pause',False); time.sleep(.3); runs(b,'paused film, after')
            finally:
                for m in films: m.close()
        right('after')
    except (L.Stop,KeyboardInterrupt,Exception) as e: expect(False,f'{type(e).__name__}: {e}')
    k=said(start); note(decoder_said=k); expect(not [x for x in k if 'booting hw version' not in x and 'transport' not in x],'the decoder complained'); L.R['wrong']=WRONG; L.save()
    print('Wrong:',*(WRONG or ['nothing']),sep='\n   '); print('Saved',L.RES); return 1 if WRONG else 0
if __name__=='__main__': sys.exit(main())
