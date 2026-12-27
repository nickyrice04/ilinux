"""Exercise the full x86 Linux development build in the private Box64 sandbox."""
from pathlib import Path
import sys,json,subprocess as sp,tempfile,os
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.graphics import pipeline as p, crosslib as g, ports
EXE=g.R/'pipeline-x86'
PROOF=g.R/'hybrid.json'
TAG='translated'
def identity():
    m=p.plan('pilot')['inputs']
    guest=g.validate()
    need(guest['commit']==m['meta']['vkd'] and b.sha(ports.BOX)==b.read(ports.BIN/'pkg/box64/verified.json')['files']['usr/bin/box64'],
        'source mismatch')
    return dict(guest=guest,arm=m,box=b.sha(ports.BOX),c=b.sha(D/'pipeline.c'),compiler=g.compiler())
def build():
    os.umask(0o077)
    need(not EXE.exists()and not PROOF.exists(),'private client exists')
    proof=identity()
    with tempfile.TemporaryDirectory(dir=g.R)as tmp:
        d=Path(tmp)
        pattern=d/'kernel.dxbc'
        env=dict(PATH='/usr/bin',HOME=tmp,TMPDIR=tmp,LANG='C')
        sp.run([p.HLSL,'-x','hlsl','-b','dxbc-tpf','-p','cs_5_0','-o',pattern,D/'pattern.hlsl'],
              check=True,timeout=10,env=dict(env,LD_LIBRARY_PATH=str(p.COMPILER/'usr/lib')))
        need(b.sha(pattern)==proof['arm']['shader'],'DXBC mismatch')
        (d/'kernel.h').write_text('_Alignas(16) static const unsigned char kernel[]={'+','.join(map(str,pattern.read_bytes()))+'};\n')
        cmd=[*g.compiler(),'-std=gnu11','-fPIE','-pie','-O2','-Wall','-Wextra','-Werror',
             '-Wl,--threads=1','-Wl,-z,max-page-size=16384','-Wl,--hash-style=both',
             '-I',d,'-isystem',g.OUT,'-isystem',p.SRC/'include',
             '-isystem',p.SRC/'khronos/Vulkan-Headers/include',D/'pipeline.c','-o',d/'client',
             '-L',g.OUT,'-lvkd3d-proton-d3d12',g.f.LIB/'libvulkan.so.1','-ldl','-lpthread','-lm']
        sp.run(cmd,env=dict(env,**g.sysenv()),check=True,timeout=20)
        out=sp.check_output(['/usr/bin/readelf','-h','-d',d/'client'],text=True)
        need('X86-64'in out and 'libvkd3d-proton-d3d12.so'in out and 'libvulkan.so.1'in out,'ELF check')
        (d/'client').replace(EXE)
    b.write(PROOF,dict(meta=proof,client=b.sha(EXE)))
    print('x86_64 D3D12 client',b.sha(EXE))
def plan(name):
    cfg=b.read(D/'hybrid.json')[name]
    meta=b.read(PROOF)
    need(meta==dict(meta=identity(),client=b.sha(EXE)),'guest binaries')
    labels=cfg['labels']
    return dict(name=name,order=study.design(labels,repeat=cfg.get('repeat',1),limit=cfg.get('limit')),
                base=labels[0],args=cfg['args'],window=cfg['window'],temperature=54,inputs=meta)
def spec(label,plan):
    arch,mode=label.split('-')
    need(arch in ('arm','box')and mode in p.MODE,'translation')
    base=p.spec(mode,plan)
    cmd=base['command']
    if arch=='box':
        cmd[cmd.index(p.PROGRAM)]=EXE
        i=cmd.index(p.LIB)
        cmd[i:i+2]=[g.OUT,'/guest','--ro-bind',ports.BOX,'/box64']
        i=cmd.index('LD_LIBRARY_PATH')
        need(cmd[i+1]=='/native','library')
        cmd[i:i+2]=['BOX64_LD_LIBRARY_PATH','/guest','--setenv','BOX64_LOG','0','--setenv','BOX64_NOBANNER','1']
        cmd.insert(len(cmd)-6,'/box64')
    cmd[-(7 if arch=='box'else 6):-(7 if arch=='box'else 6)]=['--setenv','VKD3D_DEBUG','err']
    return dict(label=label,command=cmd,allow_err=True)
def evaluate(job,s,plan):
    arch,mode=s['label'].split('-')
    need(len(job['err'])<2048,'diagnostics')
    x=p.evaluate(job,dict(label=mode),plan)
    # A wrapper may expose a different API version. Check minimum/device per process,
    # then compare the full output digest and exact physical device across all launches.
    x['api']=x['check'].pop()
    return x
if __name__=='__main__':
    if sys.argv[1:]==['--build']:build()
    else:study.cli()
