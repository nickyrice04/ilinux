"""Build VKD3D-Proton for x86-64 Linux so translation includes the D3D12 implementation."""
from pathlib import Path
import os,sys,tempfile,subprocess as sp,json,hashlib,shutil
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import benchkit as b
from benchkit import need
sys.path.insert(0,str(D.parent.parent))
from gains.graphics import native as n, obtain as g, build as tool
from gains.tools import foreign as f
R=g.BASE
OUT=R/'guest'
NAME='x86_64-linux-gnu'
def compiler(cxx=False):
    return [str(tool.LLVM.parent/('clang++'if cxx else 'clang')),'--target='+NAME,
        '--gcc-install-dir='+str(f.GCC),'--sysroot='+str(f.ROOT),'--ld-path='+str(tool.LINK),
        '-Wno-unused-command-line-argument','-isystem',str(f.ROOT/'usr/include'/NAME),'-march=x86-64-v2']
def sysenv():
    return dict(LD_LIBRARY_PATH=str(tool.LLD/'usr/lib')+':'+str(tool.TOOL/'usr/lib'))
def config():
    args=['-Wl,--threads=2','-Wl,-z,max-page-size=16384','-Wl,--hash-style=both']
    return f"""[binaries]
c = {compiler()}
cpp = {compiler(True)}
ar = '/usr/bin/ar'
widl-mingw-tools-fallback = '{n.TOOLS}/x86_64-w64-mingw32-widl'
[properties]
needs_exe_wrapper = true
sys_root = '{f.ROOT}'
[built-in options]
c_link_args = {args}
cpp_link_args = {args}
[host_machine]
system = 'linux'
cpu_family = 'x86_64'
cpu = 'x86_64'
endian = 'little'
"""
def proof():
    x=b.read(f.ROOT/'verified.json')
    need(all(b.sha(f.ROOT/k)==v for k,v in x['libraries'].items())and
         b.sha(tool.LLVM)==b.sha(tool.LLVM.parent/'clang++')==b.read(tool.TOOL/'toolchain.json')['binary']and
         b.sha(tool.LINK)==b.read(tool.LLD/'verified.json')['files'][str(tool.LINK.resolve().relative_to(tool.LLD))],
         'cross tools')
    return dict(source=n.proof(),guest=x,cc=b.sha(tool.LLVM),link=b.sha(tool.LINK),
                config=hashlib.sha256(config().encode()).hexdigest())
def command(directory,phase):
    args=n.command(directory,phase)
    idx=args.index('--chdir')
    extra=['--ro-bind',f.ROOT,f.ROOT,'--ro-bind',tool.LLD,tool.LLD,
           '--ro-bind',tool.TOOL,tool.TOOL,'--setenv','LD_LIBRARY_PATH',sysenv()['LD_LIBRARY_PATH']]
    args[idx:idx]=list(map(str,extra))
    if phase=='configure':
        args[-2:-2]=['--cross-file',str(directory/'target.ini')]
    else:args[args.index('-j')+1]='7'
    return args
def worker(path,name):
    out=Path(path)
    need(out.resolve()==out and out.parent==R and out.name.startswith('cross-')and
         (out/'target.ini').read_text()==config(),'work directory')
    logfile=out/(name+'.log')
    with logfile.open('xb')as f:
        result=sp.run(command(out,name),stdin=sp.DEVNULL,stderr=sp.STDOUT,stdout=f,timeout=455)
    if result.returncode:
        lines=logfile.read_text(errors='replace').splitlines()
        errors=[s[:180]for s in lines if 'error'in s.lower()and ' -W'not in s]
        raise SystemExit('\n'.join(errors[:4]if errors else lines[-4:])[:630])
    print(b.compact(dict(phase=name,sha=b.sha(logfile))))
def validate():
    m=b.read(OUT/'manifest.json')
    need(proof()==m['inputs']and all(b.sha(OUT/k)==v for k,v in m['files'].items())and
      {n.library(k)for k in n.DLL}.issubset(m['files'])and m['commit']==g.COMMIT,'cross build')
    return m
def make():
    os.umask(0o077)
    n.verify()
    meta=proof()
    need(not OUT.exists(),'path')
    out=Path(tempfile.mkdtemp(dir=R,prefix='cross-'))
    print(out,flush=True)
    (out/'target.ini').write_text(config())
    stages=('configure','compile')
    plan=dict(inputs=meta,commit=g.COMMIT,commands=[command(out,x)for x in stages])
    with b.session('guestcompile-vkd',plan)as r:
        for name in stages:
            b.mode_ready(r,'H',4,53)
            job=b.run_job(r,['/usr/bin/python3','-I','-B',__file__,'--child',out,name],timeout=470)
            need(json.loads(job['value'])==dict(phase=name,sha=b.sha(out/(name+'.log'))),'log')
            print(name,round(job['end']-job['begin'],3),flush=True)
            b.line(r.log,event='stage',name=name,job=job)
            b.finish(r,job)
        with tempfile.TemporaryDirectory(dir=R)as t:
            stage=Path(t)/'guest'
            stage.mkdir()
            for item in n.DLL:
                lib=out/'libs'/item/n.library(item)
                head=sp.check_output(['/usr/bin/readelf','-h',lib],text=True)
                need(lib.resolve().is_relative_to(out)and 'X86-64'in head and 'DYN'in head,'target')
                shutil.copy2(lib,stage/lib.name)
            for header in (out/'include').glob('vkd3d_*.h'):shutil.copy2(header,stage/header.name)
            need((stage/'vkd3d_d3d12.h').is_file(),'headers')
            for lib in f.RUNTIME:shutil.copy2(f.LIB/lib,stage/lib)
            b.write(stage/'manifest.json',dict(inputs=meta,commit=g.COMMIT,build=out.name,
                                              files=g.files(stage),events=r.folder.name))
            stage.rename(OUT)
    need(validate()['inputs']==meta,'changed')
    print('Ready to test translated D3D12')
if __name__=='__main__':
    if sys.argv[1:]==['--build']:make()
    elif sys.argv[1:2]==['--child'] and len(sys.argv)==4:worker(*sys.argv[2:])
    else:raise SystemExit('Use --build')
