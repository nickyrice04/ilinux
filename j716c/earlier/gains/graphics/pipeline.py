"""Direct3D 12 compute on native VKD3D-Proton. No Wine, game or virtual display."""
from pathlib import Path
import sys,os,json,tempfile,subprocess as sp,math,re,statistics as st
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.graphics import native,ports
ROOT=native.ROOT
PROGRAM=ROOT/'pipeline'
COMPILER=b.D/'bin/pkg/vkd3d'
HLSL=COMPILER/'usr/bin/vkd3d-compiler'
SRC=native.SRC
LIB=native.LIB
MODE={'serial':0,'queued':1,'packed':2}
TAG='pipeline'
def inputs():
    n=native.validate()
    files=b.read(COMPILER/'verified.json')['files']
    need(all(b.sha(COMPILER/k)==v for k,v in files.items()),'shader compiler changed')
    return dict(vkd=native.g.COMMIT,library=b.sha(LIB/'manifest.json'),compiler=b.sha(COMPILER/'verified.json'),
                files={str(f):b.sha(f)for f in ('/usr/bin/gcc','/usr/bin/bwrap',D/'pattern.hlsl',D/'pipeline.c',
                       '/usr/lib/libvulkan.so.1','/usr/lib/libvulkan_asahi.so',ports.LOADER)})
def build():
    os.umask(0o077)
    meta=inputs()
    native.verify()
    with tempfile.TemporaryDirectory(dir=ROOT)as tmp:
        p=Path(tmp)
        env=dict(PATH='/usr/bin',HOME=tmp,TMPDIR=tmp,LANG='C')
        dxbc=p/'kernel.dxbc'
        sp.run([HLSL,'-x','hlsl','-b','dxbc-tpf','-p','cs_5_0','-o',dxbc,D/'pattern.hlsl'],
             env=dict(env,LD_LIBRARY_PATH=str(COMPILER/'usr/lib')),check=True,timeout=9)
        data=dxbc.read_bytes()
        need(data.startswith(b'DXBC')and 64<len(data)<16384 and len(data)%4==0,'compute shader')
        (p/'kernel.h').write_text('_Alignas(16) static const unsigned char kernel[]={'+','.join(map(str,data))+'};\n')
        cmd=['/usr/bin/gcc','-std=gnu11','-O2','-Wall','-Wextra','-Werror','-I',p,
             '-isystem',LIB,'-isystem',SRC/'include','-isystem',SRC/'khronos/Vulkan-Headers/include',
             D/'pipeline.c','-o',p/'cmd','-L',LIB,'-lvkd3d-proton-d3d12','-lvulkan','-ldl','-lpthread','-lm']
        sp.run(cmd,env=env,timeout=22,check=True)
        (p/'cmd').replace(PROGRAM)
        b.write(ROOT/'pipeline.json',dict(meta=meta,shader=b.sha(dxbc),program=b.sha(PROGRAM)))
        print('Native D3D12',len(data),'bytes of generated shader',b.sha(PROGRAM))
def plan(name):
    cfg=b.read(D/'pipeline.json')[name]
    meta=b.read(ROOT/'pipeline.json')
    need(meta['meta']==inputs()and meta['program']==b.sha(PROGRAM),'binaries')
    labels=list(MODE)
    return dict(name=name,order=study.design(labels,limit=cfg.get('limit')),base='serial',
                args=cfg['args'],window=cfg['window'],temperature=54,inputs=meta)
def spec(label,p):
    args=['/usr/bin/bwrap','--unshare-all','--new-session','--die-with-parent','--ro-bind','/usr','/usr',
          '--symlink','usr/lib','/lib','--symlink','usr/bin','/bin','--ro-bind',PROGRAM,'/pipeline',
          '--ro-bind',LIB,'/native','--proc','/proc','--dev','/dev','--tmpfs','/tmp',
          '--ro-bind','/sys','/sys','--dev-bind',ports.GPU,ports.GPU,'--dir','/tmp/runtime',
          '--chdir','/tmp','--clearenv']
    env=dict(HOME='/tmp',XDG_RUNTIME_DIR='/tmp/runtime',XDG_CACHE_HOME='/tmp',PATH='/usr/bin',
             VK_DRIVER_FILES=ports.LOADER,LD_LIBRARY_PATH='/native',LANG='C')
    if p['name']in ('batches','dispatch','cadence','repeat'):env['VKD3D_DEBUG']='warn'
    for k,v in env.items():args+=['--setenv',k,v]
    return dict(label=label,command=[*args,'/pipeline',MODE[label],*p['args']],allow_err=True)
def p99(xs):
    return sorted(xs)[math.ceil(len(xs)*.99)-1]
def evaluate(job,s,p):
    x=json.loads(job['value'])
    label=s['label']
    mode=MODE[label]
    groups,depth,n,hz=p['args']
    diag=job['err']
    if p['name']in ('batches','dispatch','cadence','repeat'):
        need(len(diag)<65536,'diagnostic overflow')
        # Each process gets a fresh sandbox without a pipeline cache. Only this
        # exact informational cold-cache message is expected. Keep the full log.
        cold=r'^[0-9a-f]+:info:vkd3d_pipeline_library_disk_cache_initial_setup: Failed to map read-only cache: vkd3d-proton\.cache\.$'
        diag,count=re.subn(cold,'',diag,flags=re.M)
        need(count<=1,'unexpected cache messages')
    need(not re.search(r'err:|failed|error:|device lost|unsupported',diag,re.I),'diagnostic '+diag[:256])
    need('Apple M5 Max'in x['name']and x['api']>=(1<<22)+(3<<12) and x['mode']==mode and
          [x[k]for k in ('groups','depth','frames','hz')]==p['args']and
          re.fullmatch('[a-f0-9]{16}',x['hash'])and x['fences']==1+(n+1)*(depth if mode==0 else 1),
          'work or fence count')
    need(len(x['times'])==n and 0<x['ns']<=x['setup']+x['ns']<=(job['end']-job['begin'])*1e9 and
         0<x['cpu']<=x['ns']*18.1,'measurements')
    service=[];response=[]
    before=0
    late=0
    for i,(up,done) in enumerate(x['times']):
        target=i*10**9//hz if hz else up
        need(before<=up<done<=x['ns'] and target<=up,'timeline')
        before=done
        service.append((done-up)/1e6)
        response.append((done-target)/1e6)
        late+=int(hz and done>(i+1)*10**9//hz)
    return dict(check=[x['name'],x['hash'],x['api']],cpu_s=x['cpu']/1e9,rate=n*1e9/x['ns'],
         dispatches=depth*n,verified_elements=groups*128,p50_ms=st.median(response),p99_ms=p99(response),
         service_ms=st.median(service),service99_ms=p99(service),late=late,setup_s=x['setup']/1e9,
         worst_ms=max(response),work_s=x['ns']/1e9,waiting=x['fences']-1)
if __name__=='__main__':
    if sys.argv[1:]==['--build']:build()
    else:study.cli()
