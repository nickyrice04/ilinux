"""Use Mesa per child on the same physical device at a fixed work count."""
from pathlib import Path
import os,subprocess as sp,tempfile,json,sys,re,math
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.graphics import ports
B=b.D/'bin'
SRC=ports.mixed.TREE/'benchmarks/src/glbench.c'
PIN='ccf1c7332940e4b4aa808d502a8e05c2a6b41785bf05ca655b00ea37741f33ac'
EXE=B/'surface'
TAG='surface'
ITEM={'draws':(1,10000/1e6),'upload':(4,2048*2048*4/1e9),
      'readback':(2,2048*1458*4/1e9),'fill':(16,2592*1458/1e9)}
def inputs():
    need(b.sha(SRC)==PIN,'glbench changed')
    files=['/usr/bin/gcc','/usr/bin/bwrap','/usr/lib/libcrypto.so','/usr/lib/libEGL_mesa.so.0',
           '/usr/lib/libOpenGL.so.0','/usr/lib/libgallium-26.3.0-devel.so','/usr/lib/dri/zink_dri.so',
           '/usr/lib/libvulkan_asahi.so',ports.LOADER,EXE,SRC,D/'surface.c']
    return {str(k):b.sha(k)for k in files}
def build():
    os.umask(0o077)
    need(b.sha(SRC)==PIN,'source')
    with tempfile.TemporaryDirectory(dir=B)as temp:
        target=Path(temp)/'test'
        env=dict(PATH='/usr/bin',TMPDIR=temp,HOME=temp,LANG='C')
        sp.run(['/usr/bin/gcc','-I',SRC.parent,'-O2','-Wall','-Wextra','-Werror','-std=c11',D/'surface.c',
                '-o',target,'-lEGL','-lOpenGL','-lcrypto'],env=env,check=True,timeout=18)
        target.replace(EXE)
    b.write(B/'surface.json',inputs())
    print('Built fixed OpenGL tests',b.sha(EXE))
def plan(name):
    code=b.read(D/'surface.json')[name]
    meta=inputs()
    need(meta==b.read(B/'surface.json'),'build')
    labels=code['labels']
    return dict(name=name,order=study.design(labels,repeat=code.get('repeat',1),limit=code.get('limit')),
                base=labels[0],window=code['window'],temperature=53,what=code['what'],sets=code['sets'],inputs=meta)
def spec(label,p):
    need(label in ('default','zink','single','zink-single','threaded','zink-threaded')and p['what']in ITEM,'option')
    env=dict(PATH='/usr/bin',LANG='C',HOME='/tmp',XDG_CACHE_HOME='/tmp',XDG_RUNTIME_DIR='/tmp/runtime',
             VK_DRIVER_FILES=ports.LOADER,EGL_PLATFORM='surfaceless')
    if label.startswith('zink'):env['MESA_LOADER_DRIVER_OVERRIDE']='zink'
    if label.endswith('threaded'):env['mesa_glthread']='true'
    if label.endswith('single'):env['mesa_glthread']='false'
    args=['/usr/bin/bwrap','--unshare-all','--new-session','--die-with-parent','--ro-bind','/usr','/usr',
          '--symlink','usr/lib','/lib','--symlink','usr/bin','/bin','--ro-bind',EXE,'/test','--proc','/proc',
          '--dev','/dev','--tmpfs','/tmp','--ro-bind','/sys','/sys','--dev-bind',ports.GPU,ports.GPU,
          '--dir','/tmp/runtime','--chdir','/tmp','--clearenv']
    for k,v in env.items():args+=['--setenv',k,v]
    return dict(label=label,command=[*args,'/test',p['what'],p['sets']],allow_err=True)
def evaluate(job,s,p):
    f=json.loads(job['value'])
    gpu=f['gpu']
    need('Apple' in gpu and 'M5 Max'in gpu and ('zink'in gpu.lower())==s['label'].startswith('zink')and
         not any(x in gpu.lower()for x in ('pipe','soft','swrast')),'hardware '+gpu[:120])
    need(all('default value of option mesa_glthread overridden by environment'in l for l in job['err'].splitlines()),
         'driver message '+job['err'][:200])
    what=p['what']
    batch,units=ITEM[what]
    t=f['elapsed']
    need(f['what']==what and f['sets']==p['sets']and f['batch']==batch and
         0<t<=job['end']-job['begin'] and 0<f['cpu']<(job['end']-job['begin'])*18.1 and
         0<f['median_ms']<=f['p99_ms']<=f['worst']<=t*1000+.01 and
         0<f['active']<=2592*1458 and re.fullmatch('[a-f0-9]{64}',f['buffer']) and
         (re.fullmatch('[a-f0-9]{64}',f['transfer'])if what in ('upload','readback')else not f['transfer']),'result')
    return dict(check=[f['buffer'],f['transfer'],f['active']],gpu=gpu,work_s=t,cpu_s=f['cpu'],
            rate=units*batch*p['sets']/t,median_ms=f['median_ms'],p99_ms=f['p99_ms'],worst_ms=f['worst'])
if __name__=='__main__':
    if sys.argv[1:]==['--build']:build()
    else:study.cli()
