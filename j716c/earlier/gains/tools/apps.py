"""Reproduce the lab's two private, network-free native workload environments."""
from pathlib import Path
import base64,hashlib,itertools,json,lzma,os,re,shutil,subprocess as sp,sys,tempfile,time,zipfile
D=Path(__file__).resolve().parent
B=D.parent/'bin'
SOURCE=B/'sources'
DEB=B/'deb'
MIRROR='https://deb.debian.org/debian/'
PIN_KEYS={'B8B80B5B623EAB6AD8775C45B7C5D7D6350947F8','04B54C3CDCA79751B16BC6B5225629DF75B188BD','41587F7DB8C774BCCF131416762F67A0B2C39DE4'}
GODOT='Godot_v4.6.3-stable_linux.arm64'
GD_ZIP='90c70382eee1542904bf507b9bdc6e62a230ac73fd214bf3887a9e0a4d85aeed'
GD_SUMS='5938e1c970f85affe74d5be5e1d50b8c681401e0798a99ee0daef5739f567254'
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(f,alg='sha256'):
    with f.open('rb')as data:return hashlib.file_digest(data,alg).hexdigest()
def fetch(url,file,limit,redirect=False):
    if file.exists():return
    with tempfile.TemporaryDirectory(dir=file.parent)as t:
        temp=Path(t)/'new'
        sp.run(['/usr/bin/curl','--disable','--proto','=https','--proto-redir','=https','--fail','--silent',
                '--show-error','--max-time','150','--max-filesize',str(limit),'--retry','2',
                *(['--location']if redirect else []),'-o',temp,url],timeout=465,check=True)
        temp.replace(file)
def godot():
    base='https://github.com/godotengine/godot-builds/releases/download/4.6.3-stable/'
    sums=SOURCE/'SHA512-SUMS.txt'
    archive=SOURCE/(GODOT+'.zip')
    for path,size,key in [(sums,4965,GD_SUMS),(archive,70885693,GD_ZIP)]:
        fetch(base+path.name,path,size,True)
        need(path.stat().st_size==size and sha(path)==key,'engine download')
    ref,=[l.split()[0]for l in sums.read_text().splitlines() if l.split()[-1]==archive.name]
    need(sha(archive,'sha512')==ref,'engine checksum')
    with zipfile.ZipFile(archive) as z:
        need(z.namelist()==[GODOT] and z.getinfo(GODOT).file_size<350<<20,'unexpected layout')
        with z.open(GODOT)as f, tempfile.TemporaryDirectory(dir=B)as temp:
            path=Path(temp)/'godot'
            with path.open('xb')as out:shutil.copyfileobj(f,out)
            path.chmod(0o700)
            info=dict(archive=base+archive.name,sha256=GD_ZIP,sums=GD_SUMS,sha512=ref,executable=sha(path))
            path.replace(B/'godot')
    (B/'engine.json').write_text(json.dumps(info,indent=2)+'\n')
    print('Native Godot digest verified.',flush=True)
def index():
    keys=SOURCE/'keys'
    keys.mkdir(mode=0o700,exist_ok=True)
    ring=keys/'debian.gpg'
    if not ring.exists():
        blobs=[]
        for k in ('archive-key-12','archive-key-13','release-13'):
            asc=SOURCE/(k+'.asc')
            fetch('https://ftp-master.debian.org/keys/'+asc.name,asc,100000)
            blobs.append(asc.read_bytes())
        sp.run(['/usr/bin/gpg','--no-options','--homedir',keys,'--batch','--no-autostart','--dearmor',
                '--output',ring],input=b'\n'.join(blobs),check=True,timeout=15)
    meta=SOURCE/'InRelease'
    base=MIRROR+'dists/trixie/'
    fetch(base+'InRelease',meta,800000)
    status=sp.run(['/usr/bin/gpgv','--homedir', keys,'--status-fd','1','--keyring',ring,meta],
                timeout=15,check=True,stdout=sp.PIPE,stderr=sp.PIPE,text=True)
    need({x.split()[-1]for x in status.stdout.splitlines()if x.startswith('[GNUPG:] VALIDSIG ')}==PIN_KEYS,'Debian keys')
    text=meta.read_text()
    need('\nCodename: trixie\n' in text and '\nSuite: stable\n' in text,'Debian suite')
    checksum,size=re.findall(r'^ ([a-f0-9]{64})\s+(\d+) main/binary-arm64/Packages.xz$',text,re.M)[0]
    packages=SOURCE/'Packages.xz'
    fetch(base+'main/binary-arm64/Packages.xz',packages,int(size))
    need(packages.stat().st_size==int(size) and sha(packages)==checksum,'Debian index')
    return packages
def entries(source):
    # Only exact package names and verified file hashes are acted on. No package scripts run.
    desired=('Package','Version','Architecture','Depends','Pre-Depends','Provides','Filename','Size','SHA256')
    with lzma.open(source) as fp:
        rest=''
        while True:
            buf=fp.read(256*1024)
            if not buf:break
            lines=(rest+buf.decode('latin1')).split('\n\n')
            rest=lines.pop()
            for entry in lines:
                d=dict(re.findall(r'^('+'|'.join(desired)+r'): (.*)$',entry,re.M))
                if d:yield d
            time.sleep(.016)   # pace metadata decompression while other tests are in progress
        need(not rest.strip(),'incomplete package index')
def name(a):return a.split()[0].split(':')[0]
def resolve(packages):
    providers={}
    for k,d in packages.items():
        for provid in d.get('Provides','').split(', '):
            if provid:providers.setdefault(name(provid),k)
    needed=['blender','blender-data','libpython3.13-stdlib']
    found={}
    while needed:
        key=needed.pop()
        if key in found:continue
        d=packages[key]
        need(d['Architecture'] in ('arm64','all') and re.fullmatch(r'pool/main/[A-Za-z0-9.+_/\-~]+\.deb',d['Filename'])
            and not '..' in d['Filename'] and re.fullmatch(r'[a-f0-9]{64}',d['SHA256']),'unsafe package')
        found[key]={k:d[k]for k in ('Filename','SHA256','Size','Version')}
        for f in ('Pre-Depends','Depends'):
            for s in d.get(f,'').split(','):
                if not s:continue
                choices=[name(p)for p in s.split('|')]
                v=next((v for v in choices if v in packages),None)
                if not v:v=next((providers[v]for v in choices if v in providers),None)
                need(v is not None,f'missing {s}')
                needed.append(v)
    return found
def plan():
    source=index()
    items={v['Package']:v for v in entries(source)}
    found=resolve(items)
    meta=dict(index=sha(source),release=sha(SOURCE/'InRelease'),packages=found)
    (SOURCE/'deb-list.json').write_text(json.dumps(meta,indent=2)+'\n')
    print('Blender',found['blender']['Version'],len(found),'files,',sum(int(v['Size']) for v in found.values())//1000000,'MB')
    print(sorted(found,key=lambda n:-int(found[n]['Size']))[:20])
def debs():
    source=index()
    meta=json.loads((SOURCE/'deb-list.json').read_bytes())
    need(meta['index']==sha(source) and meta['release']==sha(SOURCE/'InRelease'),'different plan')
    # Resolve again to validate every archive against the signed distribution.
    found=resolve({v['Package']:v for v in entries(source)})
    need(found==meta['packages'] and sum(int(v['Size'])for v in found.values())<550e6,'package list')
    return found
def archive(p,entry):
    size=int(entry['Size'])
    fetch(MIRROR+entry['Filename'],p,size)
    need(p.stat().st_size==size and sha(p)==entry['SHA256'],'package digest '+p.name)
def unpack():
    found=debs()
    DEB.mkdir(exist_ok=True,mode=0o700)
    need(not (B/'debian').exists(),'existing private tree')
    for i,(n,entry) in enumerate(found.items()):
        archive(DEB/(n+'.deb'),entry)
        if not i%20:print(i,'of',len(found),flush=True)
    with tempfile.TemporaryDirectory(dir=B,prefix='trixie-')as temp:
        tree=Path(temp)/'tree'
        tree.mkdir(mode=0o700)
        for n in ('etc','dev','tmp','proc','home','usr','run','sys','probe'): (tree/n).mkdir()
        for n in ('bin','sbin','lib'):
            (tree/'usr'/n).mkdir()
            (tree/n).symlink_to('usr/'+n)
        for n,entry in found.items():
            f=DEB/(n+'.deb')
            need(sha(f)==entry['SHA256'],'changed archive')
            with tempfile.TemporaryFile()as payload:
                sp.run(['/usr/bin/bsdtar','-xOf',f,'data.tar.*'],stdout=payload,timeout=35,check=True)
                payload.seek(0)
                sp.run(['/usr/bin/bsdtar','-xf','-','-C',tree,'--no-same-owner','--no-same-permissions',
                        '--no-xattrs','--exclude=./usr/share/doc','--exclude=./usr/share/man','./usr'],
                       stdin=payload,timeout=85,check=True)
        need((tree/'usr/bin/blender').is_file(),'missing Blender')
        tree.rename(B/'debian')
    print('Isolated Blender executable',sha(B/'debian/usr/bin/blender'),flush=True)
if __name__=='__main__':
    os.umask(0o077)
    need(os.geteuid()==os.getuid()==1000,'desktop user')
    SOURCE.mkdir(exist_ok=True,mode=0o700)
    {'godot':godot,'plan':plan,'debs':unpack}[sys.argv[1]]()
