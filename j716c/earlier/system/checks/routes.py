"""Run only in the dedicated synthetic sound guest with a private bus."""
from contextlib import ExitStack
from pathlib import Path
import json
import os
import re
import signal
import subprocess as sp
import sys
import time

sys.path.insert(0,'/lab')
import guest as g

def pulse_service(stack):
    stack.enter_context(g.daemon('pipewire-pulse',lambda:(g.RUNTIME/'pulse/native').is_socket()))
    try:
        g.run('pactl','info',timeout=1)
    except Exception as ex:
        with (g.HOME/'pipewire-pulse.log').open('rb') as f:
            f.seek(max(0,os.fstat(f.fileno()).st_size-180))
            note=f.read(180).decode('utf8','replace')
        raise RuntimeError((str(ex)[-220:],note)) from None
    time.sleep(.25)

def command(hold=False):
    return ['/usr/bin/python3','-IBS','/tool/appaudio.py','run','--profile','plain',
            '--pin','sim.usb']+(['--hold-pulse'] if hold else [])+['--']

def start(argv):
    with (g.WORK/'child.log').open('ab') as log:
        proc=sp.Popen(argv,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=log)
    g.CHILDREN.append(proc)
    return proc

def wait_route(when,limit=1.7):
    t=time.monotonic()
    while time.monotonic()-t<limit:
        if when():return round((time.monotonic()-t)*1000,1)
        time.sleep(.05)
    return None

def app_node():
    # Only one playback stream is used. Avoid assuming PulseAudio preserved
    # the requested node name; wire-level ids are never used as app labels.
    matches=[k for k,(_,p) in g.nodes().items() if p.get('media.class')=='Stream/Output/Audio']
    if len(matches)>1:raise ValueError('unexpected playback stream count')
    return matches[0] if matches else None

def selected():
    n=app_node()
    return g.routed(n) if n else []

def tone_windows(samples,rate):
    return len(g.presence(samples[0],rate,[997.0])[997.0])

def playback(case):
    pulse=case.startswith('pulse')
    missing=case in ('native-missing','pulse-missing','pulse-start')
    hold=case in ('pulse-hold','pulse-missing')
    expected_hold=not pulse or hold
    g.make_sink('sim.speakers',prio=1000,extra='audio.rate=48000 node.force-rate=48000')
    if not missing:g.make_sink('sim.usb',prio=1200)
    source=g.WORK/'source.wav'
    g.stereo_file(source,g.RATE,997.,997.,8.,amp=.24)
    speaker=g.Rec('sim.speakers',g.WORK/'monitor.wav')
    g.wait_for(lambda:'rec.sim.speakers' in g.nodes(),2,'monitor')
    # Verify the detector against a known tone on this very null sink.
    probe=g.WORK/'reference.wav'
    g.stereo_file(probe,g.RATE,997.,997.,.7,amp=.24)
    g.play(probe,target='sim.speakers',name='reference')
    time.sleep(.12)
    hz,channels=speaker.stop()
    positive=tone_windows(channels,hz)
    if positive<5:raise RuntimeError('control tone missing')
    g.wait_for(lambda:app_node() is None,1,'reference exit')
    speaker=g.Rec('sim.speakers',g.WORK/'monitor2.wav')
    g.wait_for(lambda:'rec.sim.speakers' in g.nodes(),2,'monitor')
    time.sleep(.16)
    cli=['paplay','--client-name=synthetic','--stream-name=playback','--latency-msec=80'] if pulse else [
        'pw-cat','--playback','-P','{ node.name=subject }']
    proc=start(command(hold)+cli+[str(source)])
    try:
        result={'control_windows':positive,'missing_at_start':missing,'pulse':pulse,'hold_option':hold}
        if not missing:
            result['link_ms']=wait_route(lambda:selected()==['sim.usb'])
            result['before']=selected()
            time.sleep(.3)
            g.destroy('sim.usb')
        time.sleep(.42)
        result['absent_1']=selected()
        result['alive_1']=proc.poll() is None
        result['created_at_absence']=app_node() is not None
        time.sleep(.54)
        result['absent_2']=selected()
        result['alive_2']=proc.poll() is None
        g.make_sink('sim.usb',prio=1200)
        result['relink_ms']=wait_route(lambda:selected()==['sim.usb'])
        result['after']=selected()
        result['alive_3']=proc.poll() is None
        time.sleep(.24)
    finally:
        g.stop(proc)
    rate,channels=speaker.stop()
    result['wrong_windows']=tone_windows(channels,rate)
    result['frames']=len(channels[0])
    result['code_after_stop']=proc.returncode
    result['held']=(result['wrong_windows']==0 and result['absent_1']==result['absent_2']==[]
                    and result['after']==['sim.usb'] and all(result['alive_'+str(i)] for i in (1,2,3)))
    checks={'reference':positive>=5,'recorded':result['frames']>=rate,
            'initial':missing or result['before']==['sim.usb']}
    if expected_hold:checks['actual_hold']=result['held']
    else:checks['detect_unheld']=not result['held']
    result['checks']=checks
    return result

def mic(hold):
    # A single synthetic microphone carries 440 Hz. Leave output alone.
    g.make_sink('sim.speakers',prio=1000,extra='audio.rate=48000 node.force-rate=48000')
    g.make_sink('sim.usb',prio=1200)
    g.make_sink('sim.mic',prio=2000,media_class='Audio/Source/Virtual')
    tone=g.WORK/'fake.wav'
    g.stereo_file(tone,g.RATE,440.,440.,8.,amp=.2)
    feeder=g.play(tone,name='feed.mic',props='node.autoconnect=false',background=True)
    def ports(option,label):
        return sorted(z.strip() for z in g.run('pw-link',option).stdout.splitlines() if z.startswith(label+':'))
    g.wait_for(lambda:len(ports('-o','feed.mic'))==2,1.5,'two channels')
    incoming=ports('-i','sim.mic')
    if len(incoming)!=2:raise ValueError('bad mic')
    for a,b in zip(ports('-o','feed.mic'),incoming):g.run('pw-link',a,b)
    rows=[]
    try:
        for label,prefix in (('plain',[]),('pinned',command(hold))):
            path=g.WORK/(label+'.wav')
            p=start(prefix+['parecord','--client-name=mic-'+label,'--rate=48000','--channels=2',
                              '--format=s32le','--latency-msec=80','--file-format=wav',str(path)])
            try:
                time.sleep(1.5)
                named=[k for k,(_,pr) in g.nodes().items() if pr.get('media.class')=='Stream/Input/Audio']
                links=g.feeds(named[0]) if len(named)==1 else []
                alive=p.poll() is None
            finally:g.stop(p)
            rate,samples=g.sig.read_wav(path)
            n=len(g.presence(samples[0],rate,[440.0])[440.0])
            rows.append(dict(label=label,alive=alive,feeds=links,windows=n))
    finally:g.stop(feeder)
    return dict(recordings=rows,checks={r['label']:r['alive'] and r['feeds']==['sim.mic']
                                        and r['windows']>=10 for r in rows})
def main(case):
    g.refuse_outside_sandbox()
    g.RUNTIME.chmod(0o700)
    g.WORK.mkdir(exist_ok=False)
    versions={k:' '.join(g.run(k,'--version').stdout.split()[-2:]) for k in ('pipewire','wireplumber')}
    with ExitStack() as stack:
        g.daemons(stack)
        try:
            if case.startswith('pulse-api-'):
                sys.path.insert(0,'/opt')
                import block
                _,_,label,mode=case.split('-')
                block.backend(g,label)
            if case.startswith('pulse'):pulse_service(stack)
            if case in ('capture-base','capture-pin'):
                data=g.pin_capture()
                expect=case=='capture-pin'
                data['checks']['expected_input']=(
                    data['pinned_from']==(['sim.mic'] if expect else []) and
                    (data['pinned_440_windows']>=10 if expect else data['pinned_440_windows']==0))
            elif case=='pulse-rec':data=mic(True)
            elif case.startswith('pulse-api-'):
                data=block.run(g,label,mode=='start',command,tone_windows,wait_route,start)
            else:data=playback(case)
            data.update(versions=versions,ok=bool(data['checks']) and all(data['checks'].values()))
        finally:
            for p in g.CHILDREN:
                if p.poll() is None:g.stop(p)
    print(json.dumps(data,allow_nan=False))
if __name__=='__main__':main(sys.argv[1])
