"""Versioned local tools. No root, global compiler settings, emulator registration or autostart."""
from pathlib import Path
import sys,os,shutil,tempfile,subprocess as sp,hashlib,re,json
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import benchkit as b
from benchkit import need
sys.path.insert(0,str(D.parent.parent))
from gains.build import cache
from gains.graphics import ports
PKG=cache.PKG
H=Path.home()
B=b.D/'bin'
TOOLS={'cache':('ccache','ccache-4.14.1'),'x64':('eyelinux-x64','box64-d58d619'),
       'box':('eyelinux-x64','box64-b1a1667')}
CONFIG=b'max_size = 2G\ncompiler_check = content\ndirect_mode = false\n'
# Keep the native translator separate from the bundle of obsolete guest TLS libraries.
BOX=b'''#!/bin/sh
set -eu
path=$(/usr/bin/realpath -- "$0")
base=$(/usr/bin/dirname -- "$path")
exec "$base/bin/box64" "$@"
'''
def layout(home,tool):
    link,version=TOOLS[tool]
    return (home/'.local/bin'/link,home/'.local/share/eyelinux'/version,
            home/'.config/ccache/ccache.conf'if tool=='cache'else None)
def safe(path):
    return (path.resolve()==path and path.is_dir() and path.stat().st_uid==1000 and
            not path.stat().st_mode&0o022)
def ensure(path):
    if not path.exists():
        need(safe(path.parent),'parent')
        path.mkdir(mode=0o700)
    need(safe(path),'unsafe directory')
def checked(package,rel):
    folder=PKG/package
    src=(folder/rel).resolve(strict=True)
    need(src.is_relative_to(folder) and b.sha(src)==b.read(folder/'verified.json')['files'][
         str(src.relative_to(folder))],'package digest')
    return src
def package(tool):
    sources={}
    items={}
    if tool=='box':
        from gains.graphics import release, nextbox
        license_file=nextbox.SRC/'LICENSE'
        origin=dict(source=nextbox.URL,commit=nextbox.PIN,binary=release.BINARY,
                    tested_vectors=release.VECTORS,tested_programs=release.UPSTREAM)
        need(b.sha(nextbox.BIN)==release.BINARY and
             b.sha(license_file)=='18731c3637a3dfc5859be67db7d315d438c531396a4ed15a9c88421b520e7883',
             'candidate binary or license')
        return {'bin/box64':nextbox.BIN,'licenses/box64':license_file,'eyelinux-x64':release.WRAPPER,
                'origin.json':(json.dumps(origin,indent=2,sort_keys=True)+'\n').encode()}
    elif tool=='x64':
        sources['bin/box64']=checked('box64','usr/bin/box64')
        sources['licenses/box64']=checked('box64','usr/share/licenses/box64/LICENSE')
        items['eyelinux-x64']=BOX
        names=['box64']
    else:
        cache.verify()
        sources.update(cache.payload())
        items['ccache']=cache.RUNNER.encode()
        names=list(cache.FILES)
        for rel in ('LICENSE.html','AUTHORS.html','MANUAL.html'):
            sources['ccache-docs/'+rel]=checked('ccache','usr/share/doc/ccache/'+rel)
        for name,lic in [('fmt','LICENSE'),('hiredis','COPYING')]:
            sources['licenses/'+name]=checked(name,f'usr/share/licenses/{name}/{lic}')
        sources['licenses/Apache-2.0.txt']=Path('/usr/share/licenses/spdx/Apache-2.0.txt')
    signed={name:{k:v for k,v in b.read(PKG/name/'verified.json').items()if k!='files'}for name in names}
    items['origin.json']=(json.dumps(signed,indent=2,sort_keys=True)+'\n').encode()
    return {**items,**sources}
def digest(data):
    return hashlib.sha256(data).hexdigest()if isinstance(data,bytes)else b.sha(data)
def metadata(tool,items):
    return dict(tool=tool,files={k:digest(x) for k,x in items.items()},
                config=digest(CONFIG)if tool=='cache'else None,version=TOOLS[tool][1])
def file(path,data,mode=0o600):
    with path.open('xb')as f:
        if isinstance(data,bytes):f.write(data)
        else:
            with data.open('rb')as src:shutil.copyfileobj(src,f)
    path.chmod(mode)
def verify(home,tool,meta):
    link,dest,config=layout(home,tool)
    need(safe(dest.parent)and safe(dest)and link.is_symlink() and link.readlink()==dest/link.name and
         set(str(p.relative_to(dest))for p in dest.rglob('*')if not p.is_dir())==set(meta['files'])and
         all(not p.is_symlink()and p.stat().st_uid==1000 and not p.stat().st_mode&0o077 for p in dest.rglob('*')) and
         all(b.sha(dest/f)==v for f,v in meta['files'].items()),'deployment or link changed')
    if config:need(safe(config.parent)and not config.is_symlink()and b.sha(config)==meta['config'],'cache config changed')
def erase(home,tool,meta):
    link,dest,config=layout(home,tool)
    verify(home,tool,meta)
    link.unlink()
    if config:config.unlink()
    for name in meta['files']:(dest/name).unlink()
    for p in sorted(dest.rglob('*'),reverse=True):p.rmdir()
    dest.rmdir()
    # Only delete empty folders if we created them.
    for path in meta.get('created',[]):
        p=Path(path)
        if p in (dest.parent,home/'.config/ccache')and safe(p)and not any(p.iterdir()):p.rmdir()
def publish(home,tool):
    link,dest,config=layout(home,tool)
    need(all(safe(p)for p in (home,link.parent,home/'.config',dest.parent.parent)),'directories')
    need(not any(os.path.lexists(p)for p in (link,dest)),'destination occupied')
    if config:
        need(not any(os.path.lexists(p)for p in (config,home/'.ccache',home/'.cache/ccache',Path('/etc/ccache.conf'))),
             'existing configuration or cache')
    items=package(tool)
    meta=metadata(tool,items)
    created=[]
    for d in [dest.parent]+([config.parent]if config else []):
        if not d.exists():created.append(str(d))
        ensure(d)
    meta['created']=created
    with tempfile.TemporaryDirectory(dir=dest.parent)as tmp:
        root=Path(tmp)/'stage'
        root.mkdir()
        for name,data in items.items():
            target=root/name
            target.parent.mkdir(exist_ok=True)
            file(target,data,0o700 if name==link.name or name.startswith('bin/')else 0o600)
            need(b.sha(target)==meta['files'][name],'copy')
        dest.mkdir(mode=0o700) # O_EXCL reservation
        configured=linked=False
        try:
            root.rename(dest)
            if config:
                file(config,CONFIG)
                configured=True
            link.symlink_to(dest/link.name)
            linked=True
            verify(home,tool,meta)
        except BaseException:
            if linked and link.is_symlink() and link.readlink()==dest/link.name:link.unlink()
            if config and configured and not config.is_symlink() and config.read_bytes()==CONFIG:config.unlink()
            if dest.exists()and not root.exists():dest.rename(root)
            raise
    return meta
def run(cmd,cwd,env):
    return sp.check_output(cmd,cwd=cwd,env=env,stdin=sp.DEVNULL,timeout=16,text=True,stderr=sp.STDOUT)
def smoke(home,tool,root):
    link,dest,config=layout(home,tool)
    env=dict(PATH='/usr/bin:'+str(link.parent),LANG='C',HOME=str(root),TMPDIR=str(root))
    need(shutil.which(link.name,path=env['PATH'])==str(link),'command resolution')
    if tool in ('x64','box'):
        # Execute exactly the shipped binary and launcher without home, network or GPU access.
        summary={}
        for label in (('box','box-avx') if tool=='box' else ('box',)):
            cmd=ports.sandbox(label,False)
            n=cmd.index(str(ports.BOX))-1
            need(cmd[n]=='--ro-bind' and cmd[n+2]=='/box64'and cmd[-2:]==['/box64','/pace'],'sandbox')
            cmd[n:n+3]=['--ro-bind',dest,'/tool','--symlink','/tool/eyelinux-x64','/box64']
            r=sp.run(cmd+['--fixed','default'],input=b'go\ndone\n',stdout=sp.PIPE,stderr=sp.PIPE,timeout=29)
            need(r.returncode==0 and not r.stderr and json.loads(r.stdout.splitlines()[-1])==
                 dict(event='complete',checksum=17465344),'x86 work')
            summary[label]=dict(checked_blocks=131072,checksum=17465344)
        return summary
    env['XDG_CONFIG_HOME']=str(config.parent.parent)
    env['XDG_CACHE_HOME']=str(root/'cache')
    def c(*args):return run(['ccache',*args],root,env)
    need(c('--version').startswith('ccache version 4.14.1') and c('--get-config','compiler_check').strip()=='content'
         and c('--get-config','direct_mode').strip()=='false' and c('--get-config','max_size').strip()in ('2.0G','2G','2.0 GB')
         and not c('--get-config','remote_storage').strip(),'cache settings')
    # An edit, a newly introduced header and a flag change must invalidate old objects.
    src=root/'program.cpp'
    hdr=root/'number.h'
    src.write_text('#if __has_include("number.h")\n#include "number.h"\n#else\n#define X 6\n#endif\nint f(){return X+Y;}\n')
    hashes=[]
    for i,(header,flag)in enumerate([(None,0),(None,0),(5,0),(5,0),(9,0),(9,1),(9,0)]):
        if header is not None:hdr.write_text('#define X '+str(header)+'\n')
        direct=root/'truth.o'
        out=root/'cache.o'
        opts=['-O2','-DY='+str(flag),'-c',str(src),'-o']
        run(['/usr/bin/c++',*opts,direct],root,env)
        c('/usr/bin/c++',*opts,str(out))
        need(b.sha(direct)==b.sha(out),'object differs')
        hashes.append(b.sha(out))
    stats=dict(x.split()for x in c('--print-stats').splitlines()if x)
    need(len(set(hashes))==4 and hashes[-1]==hashes[-3]and
         int(stats['preprocessed_cache_hit'])==3 and int(stats['cache_miss'])==4,'cache reuse')
    return dict(misses=4,hits=3,sha=hashes)
def deploy(tool,option):
    need(tool in TOOLS and option in ('test','install','verify','remove')and os.geteuid()==os.getuid()==1000,'arguments')
    # The signed d58d619 package changed the result of an x86-64-v3
    # calculation without an error. Keep verification/removal available.
    need((tool,option)!=('x64','install'),'Box64 failed validation. See graphics/validate_x86.py.')
    os.umask(0o077)
    record=B/('receipt-'+tool+'.json')
    if option in ('verify','remove'):
        row=b.read(record)
        meta=row['manifest']
        need(dict(meta,created=[])==dict(metadata(tool,package(tool)),created=[]),'receipt')
        verify(H,tool,meta)
        if option=='remove':erase(H,tool,meta)
        print(tool,option,'passed')
        return
    if tool=='box':
        from gains.graphics import release
        release.qualified()
    def perform(tmp,home):
        meta=publish(home,tool)
        try:
            report=smoke(home,tool,tmp)
            verify(home,tool,meta)
            if option=='install':
                b.write(record,dict(manifest=meta,proof=report))
        except BaseException:
            erase(home,tool,meta)
            raise
        if option=='test':erase(home,tool,meta)
        print(tool,option,'passed',list(report))
    if option=='test':
        with tempfile.TemporaryDirectory(dir=B)as stage:
            home=Path(stage)
            for r in ('.local/bin','.local/share','.config','.cache'):(home/r).mkdir(parents=True)
            with tempfile.TemporaryDirectory(dir=B)as tmp:perform(Path(tmp),home)
        return
    need(not shutil.which(TOOLS[tool][0])and (tool=='cache'or not shutil.which('box64'))and
         not any(x.startswith(('CCACHE_','BOX64_','LD_PRELOAD','LD_LIBRARY_PATH'))for x in os.environ)
         and all(os.getenv('XDG_'+s+'_HOME',str(H/r))==str(H/r) for s,r in
             [('CACHE','.cache'),('DATA','.local/share'),('CONFIG','.config')]),'existing command or user override')
    with tempfile.TemporaryDirectory(dir=B)as tmp:perform(Path(tmp),H)
if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('Use test, install, verify or remove, followed by cache or box.')
    deploy(sys.argv[2],sys.argv[1])
