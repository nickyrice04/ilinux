"""Isolated graph check with positive control on both sinks."""
from pathlib import Path
import os,sys,subprocess as sp,time

def backend(g, label):
    g.refuse_outside_sandbox()
    g.run('/usr/bin/cc','-Wall','-Wextra','-Werror','-O1','-std=c11','/opt/pa-ready.c',
          '-lpulse-simple','-lm','-o','/output/pa-ready',timeout=2)
    if label=='rules':
        import rules
        for path,body in rules.files('pa-ready','sim.usb').items():
            if not path.is_relative_to(g.HOME/'.config/pipewire'):raise ValueError('path')
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('x') as f:f.write(body)

def run(g, label, missing, command, tone, wait, start):
    g.refuse_outside_sandbox()
    g.make_sink('sim.speakers',prio=1600,extra='audio.rate=48000 node.force-rate=48000')
    def usb():
        g.make_sink('sim.usb',prio=1100)
        return time.monotonic()
    if not missing:usb()
    def recording(name,filename):
        return g.Rec('sim.'+name,g.WORK/(filename+'.wav'))
    def finish(rec):
        rate,data=rec.stop()
        return len(data[0]),tone(data,rate)
    ref=recording('speakers','ref')
    src=g.WORK/'tone.wav'
    g.stereo_file(src,g.RATE,997.,997.,.62,amp=.24)
    g.play(src,target='sim.speakers',name='test.tone')
    time.sleep(.13)
    _,n=finish(ref)
    if n<5:raise AssertionError('missing positive control')
    bridge=label in ('bridge','quiet')
    env=dict(os.environ)
    prefix=[]
    relay=None
    if bridge:
        switch=' node.passive=true' if label=='quiet' else ''
        relay=start(['pw-loopback','-n','lab.usb','-c','2','-P','sim.usb','-i',
                 '{ media.class=Audio/Sink node.name=sim.bridge node.virtual=true priority.session=1 }',
                 '-o','{ node.name=sim.link node.dont-fallback=true node.dont-move=true node.linger=true'+switch+' }'])
        g.wait_for(lambda:'sim.bridge' in g.nodes() and 'sim.link' in g.nodes(),2,'relay ready')
        env['PULSE_SINK']='sim.bridge'
        env['PULSE_PROP']='node.dont-fallback=true node.dont-move=true node.linger=true'
    elif label in ('plain','hold'):prefix=command(label=='hold')
    elif label!='rules':raise ValueError('case')
    def binding():
        nodes=g.nodes()
        names=[k for k,(_,v) in nodes.items() if v.get('media.class')=='Stream/Output/Audio' and k!='sim.link']
        if len(names)>1:raise ValueError('unexpected streams')
        pairs=g.link_pairs()
        endpoint=g.routed(names[0],pairs) if names else []
        return [endpoint,g.routed('sim.link',pairs)] if bridge else [endpoint]
    def default():
        text=g.run('wpctl','inspect','@DEFAULT_AUDIO_SINK@',timeout=1,check=False)
        return 'node.name = "sim.speakers"' in text.stdout
    want=[['sim.bridge'],['sim.usb']] if bridge else [['sim.usb']]
    missing_target=[['sim.bridge'],[]] if bridge else [[]]
    spec={'label':label,'missing':missing,'control_windows':n,'default_speaker_before':default()}
    if bridge:
        def states():
            return {v['info']['props']['node.name']:v['info'].get('state') for v in g.dump()
                    if v.get('info',{}).get('props',{}).get('node.name') in ('sim.bridge','sim.link','sim.usb')
                    and v.get('type')=='PipeWire:Interface:Node'}
        def relay_ticks():
            fields=Path('/proc/'+str(relay.pid)+'/stat').read_text().split(') ')[1].split()
            return sum(int(fields[x]) for x in (11,12))
        time.sleep(.2)
        a=relay_ticks()
        time.sleep(.5)
        spec.update(idle_ticks=relay_ticks()-a,idle_hz=os.sysconf('SC_CLK_TCK'),idle=states())
    speaker=recording('speakers','spkr')
    ticks=g.WORK/'events'
    with ticks.open('xb') as out,(g.WORK/'child.log').open('ab') as err:
        p=sp.Popen(prefix+['/output/pa-ready'],env=env,stdout=out,stderr=err,stdin=sp.DEVNULL)
    g.CHILDREN.append(p)
    try:
        if not missing:
            spec['startup_observed_ms']=wait(lambda:binding()==want)
            spec['before']=binding()
            time.sleep(.46)
            g.destroy('sim.usb')
        time.sleep(.53)
        spec['absent_1']=binding()
        spec['alive_1']=p.poll() is None
        time.sleep(.5)
        spec['absent_2']=binding()
        spec['default_speaker_absent']=default()
        restore_start=time.monotonic()
        ready=usb()
        spec['relink_observed_ms']=wait(lambda:binding()==want)
        spec['after']=binding()
        actual=recording('usb','actual')
        time.sleep(.67)
        spec['usb_frames'],spec['usb_windows']=finish(actual)
        spec['default_speaker_returned']=default()
        spec['alive_2']=p.poll() is None
        spec['relay_up']=None if relay is None else (relay.poll() is None)
        events=ticks.read_text().splitlines()
    finally:
        g.stop(p)
        if relay is not None:g.stop(relay)
    spec['speaker_frames'],spec['wrong_windows']=finish(speaker)
    times={k:float(v) for k,v in map(str.split,events)}
    if 'start' not in times:raise RuntimeError('no client start')
    spec['marks_ms']={k:round((v-times['start'])*1000,2) for k,v in times.items()}
    spec['add_ms']=round((restore_start-times['start'])*1000,2)
    spec['ready_ms']=round((ready-times['start'])*1000,2)
    spec['first_write_before_add']=times.get('first',ready)<restore_start
    spec['progress_before_add']=times.get('steady',ready)<restore_start
    spec['checks']={
        'run':spec['alive_1'] and spec['alive_2'] and spec['relay_up'] is not False,
        'primary':missing or spec['before']==want,
        'restored':spec['after']==want and spec['usb_windows']>=6,
        'control':spec['control_windows']>=5 and spec['speaker_frames']>48000,
        'delivery':'first' in times and 'steady' in times,
        'other_default':all(spec['default_speaker_'+t] for t in ('before','absent','returned')),
    }
    if label=='plain':
        spec['checks']['exposed']=spec['wrong_windows']>=5 and spec['absent_2']==[['sim.speakers']]
    else:
        spec['checks']['private']=spec['wrong_windows']==0 and spec['absent_1']==spec['absent_2']==missing_target
    return spec
