"""Extract only the private amd64 cross C runtime and headers. No postinstall."""
from pathlib import Path
import os,re,sys,json,tempfile,subprocess as sp
sys.path.insert(0,str(Path(__file__).resolve().parent))
from apps import B,DEB,SOURCE,sha,index,entries,need,archive,fetch,MIRROR
TARGET=B/'cross'
WANTED={'libc6','libc6-dev','linux-libc-dev','libvulkan1'}
def amd64():
    index()
    name='main/binary-amd64/Packages.xz'
    sha256,size=re.findall(r'^ ([a-f0-9]{64})\s+(\d+) main/binary-amd64/Packages.xz$',
                           (SOURCE/'InRelease').read_text(),re.M)[0]
    p=SOURCE/'Packages-amd64.xz'
    fetch(MIRROR+'dists/trixie/'+name,p,int(size))
    need(p.stat().st_size==int(size) and sha(p)==sha256,'amd64 index')
    return p
def prepare():
    os.umask(0o077)
    need(os.geteuid()==os.getuid()==1000,'user')
    p=amd64()
    found={}
    for row in entries(p):
        name=row['Package']
        if name in WANTED:
            need(row['Architecture']in ('all','amd64')and int(row['Size'])<=9000000 and
                 re.fullmatch(r'pool/main/[A-Za-z0-9.+_/\-~]+\.deb',row['Filename']) and
                 '..'not in row['Filename']and re.fullmatch('[a-f0-9]{64}',row['SHA256']),'package')
            found[name]={k:row[k]for k in ('Version','Filename','Size','SHA256')}
    need(set(found)==WANTED,'missing '+str(WANTED-set(found)))
    need(not TARGET.exists(),'already extracted')
    with tempfile.TemporaryDirectory(dir=B)as temp:
        tree=Path(temp)/'cross'
        tree.mkdir()
        for k,row in found.items():
            f=DEB/(k+'-amd64.deb')
            archive(f,row)
            with tempfile.TemporaryFile()as stream:
                sp.run(['/usr/bin/bsdtar','-xOf',f,'data.tar.*'],stdout=stream,check=True,timeout=20)
                stream.seek(0)
                sp.run(['/usr/bin/bsdtar','-xf','-','-C',tree,'--no-same-owner','--no-same-permissions',
                        '--no-xattrs','--exclude=./usr/share','./usr'],stdin=stream,check=True,timeout=25)
        checks={}
        for name in ('crt1.o','crti.o','crtn.o','libc.so.6','ld-linux-x86-64.so.2','libvulkan.so.1','libm.so.6'):
            path=tree/'usr/lib/x86_64-linux-gnu'/name
            need(path.is_file()and path.resolve().is_relative_to(tree),'private library '+name)
            checks[name]=sha(path)
        meta=dict(index=sha(p),release=sha(SOURCE/'InRelease'),packages=found,objects=checks)
        (tree/'verified.json').write_text(json.dumps(meta,indent=2)+'\n')
        tree.rename(TARGET)
        print('Verified:',*sorted(found))
if __name__=='__main__':prepare()
