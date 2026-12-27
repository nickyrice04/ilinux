"""C++ support for a cross-compiled, private Linux test. Signed index. No package scripts."""
from pathlib import Path
import re,os,sys,tempfile,subprocess as sp,json
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from cross import amd64,WANTED
from apps import B,DEB,SOURCE,sha,need,entries,archive
ROOT=B/'guest'
TARGET='x86_64-linux-gnu'
LIB=ROOT/'usr/lib'/TARGET
GCC=ROOT/'usr/lib/gcc'/TARGET/'14'
RUNTIME=('libstdc++.so.6','libgcc_s.so.1','libatomic.so.1')
EXTRA={'libgcc-s1','libgcc-14-dev','libstdc++-14-dev','libstdc++6','libatomic1'}
def prepare():
    os.umask(0o077)
    need(os.geteuid()==os.getuid()==1000 and not ROOT.exists(),'private path')
    index=amd64()
    old=json.loads((B/'cross/verified.json').read_text())
    need(old['index']==sha(index),'changed package index')
    packages={}
    for row in entries(index):
        name=row['Package']
        if name not in WANTED|EXTRA:continue
        if name in WANTED and old['packages'][name]['SHA256']!=row['SHA256']:continue
        need(name not in packages and row['Architecture']in ('all','amd64')and
             int(row['Size'])<12000000 and re.fullmatch(r'pool/main/[A-Za-z0-9.+_/\-~]+\.deb',row['Filename'])and
             '..'not in row['Filename']and re.fullmatch('[0-9a-f]{64}',row['SHA256']),'package')
        packages[name]={k:row[k]for k in ('Version','Filename','Size','SHA256')}
    need(set(packages)==WANTED|EXTRA,'missing '+str((WANTED|EXTRA)-set(packages)))
    with tempfile.TemporaryDirectory(dir=B)as t:
        dest=Path(t)/'sysroot'
        dest.mkdir()
        for name,info in packages.items():
            f=DEB/(name+'-amd64.deb')
            archive(f,info)
            with tempfile.TemporaryFile()as fd:
                sp.run(['/usr/bin/bsdtar','-xOf',f,'data.tar.*'],stdout=fd,check=True,timeout=20)
                fd.seek(0)
                sp.run(['/usr/bin/bsdtar','-xf','-','-C',dest,'--no-same-owner','--no-same-permissions',
                        '--no-xattrs','--exclude=./usr/share','./usr'],stdin=fd,check=True,timeout=30)
        (dest/'lib').symlink_to('usr/lib')
        (dest/'lib64').mkdir()
        (dest/'lib64/ld-linux-x86-64.so.2').symlink_to('../usr/lib/'+TARGET+'/ld-linux-x86-64.so.2')
        files={}
        for p in [*(LIB/k for k in (*RUNTIME,'libc.so.6','libm.so.6','libvulkan.so.1')),
                  *(GCC/k for k in ('libstdc++.so','crtbeginS.o','crtendS.o','libgcc.a'))]:
            k=str(p.relative_to(ROOT))
            path=dest/k
            need(path.is_file()and path.resolve().is_relative_to(dest),'library '+k)
            files[k]=sha(path)
        meta=dict(index=sha(index),release=sha(SOURCE/'InRelease'),packages=packages,libraries=files)
        (dest/'verified.json').write_text(json.dumps(meta,indent=2)+'\n')
        dest.rename(ROOT)
        print('Cross compiler runtime ready',sorted(packages))
if __name__=='__main__':prepare()
