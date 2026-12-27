"""Check x86-64 Linux ELF compatibility with ordinary 4 KiB segments on 16 KiB Linux."""
from pathlib import Path
import json,sys,os,tempfile,subprocess as sp,hashlib,re
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.graphics import ports
q=ports.build
B=q.BIN
TAG='pages'
def regular(gpu,pie=True):
    return B/('pace-4k-'+('pie'if pie else 'fixed')+('-gpu'if gpu else '-cpu'))
def start():
    deb=B/'deb/libc6-dev-amd64.deb'
    aux=q.LIB/'Scrt1.o'
    need(b.sha(deb)==b.read(q.CROSS/'verified.json')['packages']['libc6-dev']['SHA256'],'archive')
    stream=sp.check_output(['/usr/bin/bsdtar','-xOf',deb,'data.tar.*'],timeout=7)
    item=sp.check_output(['/usr/bin/bsdtar','-xOf','-','./usr/lib/x86_64-linux-gnu/Scrt1.o'],input=stream,timeout=7)
    need(item==aux.read_bytes()and 1000<len(item)<8192,'crt')
    return aux
def identity():
    return dict(start=b.sha(q.LIB/'Scrt1.o'),ref=ports.identity(),pages=os.sysconf('SC_PAGESIZE'),
                source=b.sha(__file__),headers=q.inputs()['headers'])
def build():
    os.umask(0o077)
    meta=identity()
    crt=start()
    records={}
    for gpu in (False,True):
        for pie in (False,True):
            with tempfile.TemporaryDirectory(dir=B)as tmp:
                env=dict(PATH='/usr/bin',HOME=tmp,TMPDIR=tmp,LANG='C',
                         LD_LIBRARY_PATH=str(q.LLD/'usr/lib')+':'+str(q.TOOL/'usr/lib'))
                target=Path(tmp)/'executable'
                obj=Path(tmp)/'pace.o'
                cmd=[q.LLVM,'-std=c11','-O3','-Wall','-Wextra','-Werror','-pthread','-fno-omit-frame-pointer',
                     '-I',q.VK,'-I',q.VK/'include',q.ARCHES['x64'],q.MAIN]
                if not gpu:cmd+=['-DPACE_CPU_ONLY']
                cmd+=['--target=x86_64-linux-gnu','--sysroot='+str(q.CROSS),'-isystem',
                      q.CROSS/'usr/include/x86_64-linux-gnu','-fPIE'if pie else '-fno-pie','-c','-o',obj]
                sp.run(cmd,check=True,env=env,timeout=20)
                link=[q.LINK,'--threads=1','-m','elf_x86_64','-dynamic-linker','/lib64/ld-linux-x86-64.so.2',
                      '-z','max-page-size=4096','-z','relro','-z','now','--hash-style=both']
                if pie:link+=['-pie']
                link+=[crt if pie else q.LIB/'crt1.o',q.LIB/'crti.o',obj,q.LIB/'libc.so.6',q.LIB/'libm.so.6']
                if gpu:link.append(q.LIB/'libvulkan.so.1')
                sp.run([*link,q.LIB/'crtn.o','-o',target],check=True,env=env,timeout=20)
                lines=sp.check_output(['/usr/bin/readelf','-Wl',target],text=True,env=env,timeout=5).splitlines()
                align=[line.split()[-1]for line in lines if line.lstrip().startswith('LOAD ')]
                need(len(align)>=3 and set(align)=={'0x1000'}and
                     any(('file type is '+('DYN'if pie else 'EXEC'))in line for line in lines),'ELF')
                dest=regular(gpu,pie)
                target.replace(dest)
                records[dest.name]=b.sha(dest)
                print(dest.name,align)
    b.write(B/'pages.json',dict(meta=meta,files=records))
def command(label,chains,seconds):
    need(label in ('box','box-pie','box-4k','arm'),'engine')
    gpu=bool(chains)
    argv=ports.sandbox('arm'if label=='arm'else 'box',gpu)
    if label in ('box-pie','box-4k'):
        index=argv.index('/pace')
        need(argv[index-1]==str(B/('pace-x64-'+('vulkan'if gpu else 'cpu'))),'source')
        argv[index-1]=str(regular(gpu,label=='box-pie'))
    return [*argv,str(seconds),'1','default',str(chains)]
def spec(label,p):
    return dict(label=label,command=command(label,p['chains'],p['seconds']),allow_err=True)
def evaluate(job,s,p):
    return ports.evaluate(job,s,p)
def plan(name):
    r=b.read(B/'pages.json')
    need(r['meta']==identity() and r['meta']['pages']==16384 and
          all(b.sha(B/name)==v for name,v in r['files'].items()),'tools')
    record=b.read(D/'pages.json')[name]
    labels=record['labels']
    return dict(name=name,inputs=r,order=study.design(labels,limit=record.get('limit')),base=labels[0],
                window=record['seconds']+9,temperature=54,workers=1,seconds=record['seconds'],chains=record['chains'])
if __name__=='__main__':
    if sys.argv[1:]==['--build']:build()
    else:study.cli()
