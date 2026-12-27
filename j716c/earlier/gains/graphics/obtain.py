"""Acquire only pinned source, SPIR-V headers and native build tools.
No global install, build hook, credentials, Wine prefix, game or Steam client.
"""
from pathlib import Path
import os,sys,tempfile,subprocess as sp,tarfile,re,shutil,json
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import benchkit as b
from benchkit import need
sys.path.insert(0,str(D.parent.parent))
from gains.tools import apps
BASE=apps.B/'direct'
TOOLS=BASE/'tools'
SOURCE=BASE/'source'
MODULES=BASE/'modules'
COMMIT='91320c71a02fcd8852d427c73c8e7cd2351cdb14'
PKGS={'mingw-w64-tools','meson','ninja-build'}
SPIRV='KhronosGroup/SPIRV-Headers'
DX='HansKristian-Work/dxil-spirv'
BC='doitsujin/dxbc-spirv'
ROOT='HansKristian-Work/vkd3d-proton'
# No recursive checkout. Only the headers and libraries used by the build.
NEEDED={ROOT:{'khronos/SPIRV-Headers':SPIRV,'khronos/Vulkan-Headers':'KhronosGroup/Vulkan-Headers',
              'subprojects/dxil-spirv':DX},
        DX:{'third_party/spirv-headers':SPIRV,'subprojects/dxbc-spirv':BC},
        BC:{'submodules/spirv_headers':SPIRV}}
def files(root):
    return {str(p.relative_to(root)):b.sha(p)for p in sorted(root.rglob('*'))if p.is_file()}
def setup():
    need(os.getuid()==os.geteuid()==1000,'owner')
    os.umask(0o077)
    BASE.mkdir(exist_ok=True)
    MODULES.mkdir(exist_ok=True)
    need(BASE.resolve()==BASE and MODULES.resolve()==MODULES and not BASE.stat().st_mode&0o077,'path')
def tools():
    setup()
    index=apps.index()
    rows={}
    for row in apps.entries(index):
        if row.get('Package')in PKGS:
            name=row['Package']
            need(row['Architecture'] in ('arm64','all')and 10000<int(row['Size'])<=9000000 and
                 re.fullmatch('pool/main/[A-Za-z0-9.+_/~:-]+[.]deb',row['Filename']) and
                 '..'not in row['Filename']and re.fullmatch('[a-f0-9]{64}',row['SHA256']),'package')
            rows[name]={k:row[k]for k in ('Filename','Version','Size','SHA256')}
    need(set(rows)==PKGS,'packages '+str(set(rows)))
    with tempfile.TemporaryDirectory(dir=BASE)as d:
        folder=Path(d)/'tools'
        folder.mkdir()
        for name,row in rows.items():
            deb=apps.DEB/(name+'.deb')
            apps.archive(deb,row)
            with tempfile.TemporaryFile()as stream:
                sp.run(['/usr/bin/bsdtar','-xOf',deb,'data.tar.*'],stdout=stream,check=True,timeout=16)
                stream.seek(0)
                sp.run(['/usr/bin/bsdtar','-xf','-','-C',folder,'--no-same-owner','--no-same-permissions',
                       '--no-xattrs','./usr'],stdin=stream,timeout=26,check=True)
            print(name,row['Version'],flush=True)
        meta=dict(index=b.sha(index),sources=rows,files=files(folder))
        need(not TOOLS.exists(),'already unpacked')
        folder.rename(TOOLS)
        b.write(BASE/'packages.json',meta)
def git(repo,command,*,out=sp.PIPE):
    env=dict(PATH='/usr/bin',HOME='/nonexistent',LANG='C',GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL='/dev/null',
             GIT_TERMINAL_PROMPT='0',GIT_ALLOW_PROTOCOL='https',GIT_OPTIONAL_LOCKS='0',GIT_LFS_SKIP_SMUDGE='1')
    args=['/usr/bin/git','-C',str(repo),'-c','credential.helper=','-c','core.hooksPath=/dev/null',
          '-c','gc.auto=0','-c','fetch.fsckObjects=true','-c','http.followRedirects=false',*command]
    result=sp.run(args,env=env,stdin=sp.DEVNULL,stdout=out,stderr=sp.PIPE,timeout=155)
    if result.returncode:raise ValueError(str(command)[:154]+' '+result.stderr.decode(errors='replace')[:256])
    return result.stdout
def get(repo,sha):
    need(re.fullmatch('[a-f0-9]{40}',sha)and repo in {ROOT,DX,BC,SPIRV,'KhronosGroup/Vulkan-Headers'},'identity')
    local=MODULES/sha
    if not local.exists():
        url='https://github.com/'+repo+'.git'
        with tempfile.TemporaryDirectory(dir=MODULES)as folder:
            bare=Path(folder)/'checkout'
            bare.mkdir()
            git(bare,['init','--bare','--template=','--quiet'])
            git(bare,['fetch','--depth=1','--no-recurse-submodules','--no-tags','--quiet',url,sha])
            git(bare,['update-ref','refs/heads/verified',sha])
            bare.rename(local)
    need(local.resolve()==local and git(local,['rev-parse','refs/heads/verified^{commit}']).decode().strip()==sha,
         'commit hash')
    git(local,['fsck','--strict','--no-reflogs','--no-progress',sha])
    return local
def assemble(repo,sha,root):
    checkout=get(repo,sha)
    root.mkdir(exist_ok=True,parents=True)
    need(root.resolve()==root and not any(root.iterdir()),'empty directory')
    with tempfile.TemporaryFile()as archive:
        git(checkout,['archive','--format=tar',sha],out=archive)
        need(archive.tell()<300*1024**2,'source size')
        archive.seek(0)
        with tarfile.open(fileobj=archive)as bundle:
            bundle.extractall(root,filter='data')
    links={}
    print(repo,sha,flush=True)
    for directory,source in NEEDED.get(repo,{}).items():
        row=git(checkout,['ls-tree',sha,'--',directory]).decode().strip()
        m=re.fullmatch(r'160000 commit ([a-f0-9]{40})\t'+re.escape(directory),row)
        need(m,'gitlink '+row)
        links[directory]=assemble(source,m[1],root/directory)
    return dict(repo=repo,commit=sha,submodules=links)
def download():
    setup()
    need(not SOURCE.exists(),'existing source')
    with tempfile.TemporaryDirectory(dir=BASE)as temp:
        root=Path(temp)/'source'
        chosen=assemble(ROOT,COMMIT,root)
        profile=root/'VP_D3D12_VKD3D_PROTON_profile.json'
        need(b.sha(profile)==b.sha(apps.B/'sources/vkd3d-profile.json'),'profile differs')
        need(all(p.resolve().is_relative_to(root)for p in root.rglob('*')if p.is_symlink()),'symlink')
        meta=dict(chosen=chosen,files=files(root))
        root.rename(SOURCE)
        b.write(BASE/'source.json',meta)
if __name__=='__main__':
    if sys.argv[1:]==['--tools']:tools()
    elif sys.argv[1:]==['--download']:download()
    else:raise SystemExit('Use --tools or --download.')

