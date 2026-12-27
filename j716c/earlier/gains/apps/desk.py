"""Exercise the installed GNU OpenMP libraries on generated OCR and imaging data."""
from pathlib import Path
import sys,os,json,time,resource,hashlib,subprocess as sp,tempfile,difflib,re,statistics as st
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
if __name__=='__main__' and sys.argv[1:2]==['--child']:
    def need(test,why):
        if not test:raise RuntimeError(why)
else:
    import study
    from study import b,need
    sys.path.insert(0,str(D.parent.parent))
    from gains.schedule.wait import env_for
TAG='apps'
B=D.parent/'bin'
DOC=B/'letters.pgm'
FONT=Path('/usr/share/fonts/liberation/LiberationMono-Regular.ttf')
MAGICK='/usr/bin/magick'
TESS='/usr/bin/tesseract'
def lines():
    phrases=['A small group of workers starts the next frame',
             'Software should finish jobs on time and save energy',
             'A passing cloud casts a shadow on the rocks below',
             'Water covers most of the visible planet',
             'Parallel code can share work across the machine',
             'Twenty trees grow along the winding garden path']
    return [f'Row {i+11}   {phrases[i%len(phrases)]}   {3017+i*79}'for i in range(24)]
def setup():
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=B)as tmp:
        p=Path(tmp)/'letters.pgm'
        args=[MAGICK,'-size','1664x1300','xc:white','-font',FONT,'-fill','black','-pointsize','36']
        for i,line in enumerate(lines()):args+=['-draw',f"text 45,{56+52*i} '{line}'"]
        env=dict(HOME=tmp,PATH='/usr/bin',LANG='C',OMP_NUM_THREADS='1',MAGICK_THREAD_LIMIT='1')
        sp.run([*args,'-colorspace','Gray','-depth','8',p],timeout=10,env=env,check=True)
        raw=sp.check_output([TESS,p,'stdout','--psm','6','-l','eng'],timeout=10,env=env)
        match=similarity(raw)
        need(match>.95,'calibration')
        if DOC.exists():need(b.sha(DOC)==b.sha(p),'input already exists with different contents')
        else:p.rename(DOC)
        print('OCR characters',len(raw),'agreement',round(match,5),'sha256',b.sha(DOC))
def similarity(raw):
    a=' '.join(' '.join(lines()).split())
    z=' '.join(raw.decode('utf8').split())
    return difflib.SequenceMatcher(a=a,b=z,autojunk=False).ratio()
def command(name):
    if name=='ocr':
        return [TESS,str(DOC),'stdout','--psm','6','-l','eng']
    if name=='filter':
        return [MAGICK,'-limit','memory','2GiB','-limit','disk','0','-size','1920x1080',
                'gradient:#3857c5-#e18743','-virtual-pixel','mirror','-wave','11x147','-rotate','8.5',
                '-sigmoidal-contrast','4x50%','-unsharp','0x1.4+0.8+0.02','-resize','1280x720!',
                '-depth','8','RGB:-']
    raise ValueError(name)
def measure(name,reps):
    need(1<=reps<=150,'repetitions')
    cmd=command(name)
    checks=[]
    lengths=[]
    timings=[]
    u=resource.getrusage(resource.RUSAGE_CHILDREN)
    for i in range(reps):
        now=time.monotonic_ns()
        data=sp.check_output(cmd,timeout=8)
        timings.append(time.monotonic_ns()-now)
        checks.append(hashlib.sha256(data).hexdigest())
        lengths.append(len(data))
        if not i:
            match=similarity(data) if name=='ocr' else float(len(set(data))>=100)
    z=resource.getrusage(resource.RUSAGE_CHILDREN)
    need(len(set(checks))==len(set(lengths))==1 and match>.95,'outputs')
    print(json.dumps(dict(reps=reps,program=cmd,digest=checks[0],length=lengths[0],agreement=match,
          timing=timings,cpu=z.ru_utime+z.ru_stime-u.ru_utime-u.ru_stime)))
def spec(label,p):
    name=label
    label=label.removesuffix('-local')
    if re.fullmatch('limit(1|2|3|4|6|9|12|15|16|17|18)',label):
        omp={'OMP_THREAD_LIMIT':label[5:]}
    else:omp=env_for('gcc',label)
    env=dict(HOME=str(B/'desk-home'),LANG='C',PATH='/usr/bin',MAGICK_OCL_DEVICE='OFF',**omp)
    prefix=['/usr/bin/uclampset','-M','754','--']if name!=label else []
    return dict(label=name,prefix=prefix,command=['/usr/bin/python3','-I','-B',Path(__file__).resolve(),'--child',
                p['kind'],p['reps']],env=env)
def evaluate(job,s,p):
    x=json.loads(job['value'])
    times=x['timing']
    need(x['program']==command(p['kind']) and re.fullmatch('[a-f0-9]{64}',x['digest']) and
        len(times)==x['reps']==p['reps'] and min(times)>0 and sum(times)<(job['end']-job['begin'])*1e9 and
        x['agreement']>.95 and (x['length']==1280*720*3 if p['kind']=='filter' else x['length']>1200),
        'results')
    return dict(check=x['digest'],rate=1e9/st.mean(times),p50_ms=st.median(times)/1e6,
                cpu_s=x['cpu'],work_s=sum(times)/1e9,agreement=x['agreement'])
def plan(name):
    kind,_=name.split('-')
    record=b.read(D/'desk.json')[name]
    files=[Path('/usr/lib/libgomp.so.1'),Path(TESS if kind=='ocr'else MAGICK)]
    if kind=='ocr':files+=[DOC,Path('/usr/share/tessdata/eng.traineddata')]
    elif kind=='filter':
        files+=sorted(m for m in Path('/usr/lib').glob('libMagick*so')if m.is_file())
    else:raise ValueError(kind)
    choices=record['labels']
    return dict(name=name,kind=kind,base=choices[0],window=record['window'],reps=record['reps'],
                inputs={f.name:b.sha(f)for f in files},temperature=55,
                order=study.design(choices,repeat=record.get('repeat',1),limit=record.get('limit')))
if __name__=='__main__':
    if sys.argv[1:]==['--prepare']:setup()
    elif sys.argv[1:2]==['--child']and len(sys.argv)==4:measure(sys.argv[2],int(sys.argv[3]))
    else:study.cli()
