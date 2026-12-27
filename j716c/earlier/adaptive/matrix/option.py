"""Manage only the extra matrix pool in the local CPU module. No system paths."""
import argparse,hashlib,json,os,stat,tempfile
from pathlib import Path
D=Path(__file__).resolve().parent
SOURCE=D/'lanes'
DEST=D.parents[1]/'cpu/matrix'
OLD=D.parent/'before/matrix'
WRAPPER='eyelinux_sgemm.py'
ORIGINAL='fd2aeb37c79e037292ad12b82a52520d59e720c7451ac3ed713fb1c8b6df9fdb'
RECEIPT='8b7d71dec4dbfad40d05f8f68e376463b8eb7b1cc0af1de9c7c1ffabe0b0ab6d'
TEST='9ad76e9c30e8da9d617130af1b8eea556df3b70222e8816ab4afcdc8e9be11e7'
PLACEMENT='5f7aca08ec5bc52a371825f9fcfd2e6a07b8435a9e81f3f02af9d0e44db0011c'
EXTRA=['team.c','team.so','test_team.py','test_spread.py']
def need(value,reason):
    if not value:raise RuntimeError(reason)
def verified(path,want):
    info=path.lstat()
    need(info.st_uid==os.getuid() and stat.S_ISREG(info.st_mode) and info.st_nlink==1 and
         info.st_mode&0o022==0,'unsafe path '+str(path))
    data=path.read_bytes()
    need(hashlib.sha256(data).hexdigest()==want,'unexpected content '+str(path))
    return data
def publish(path,data,*,new=False):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False)as f:
        temp=Path(f.name)
        f.write(data)
        if path.suffix=='.so':os.fchmod(f.fileno(),0o700)
    try:
        if new:os.link(temp,path)
        else:temp.replace(path)
    finally:temp.unlink(missing_ok=True)
def manage(action):
    need(os.getuid()==os.geteuid()==1000,'run as normal user')
    for p in [D,SOURCE,DEST,OLD.parent]:
        st=p.lstat()
        need(stat.S_ISDIR(st.st_mode) and st.st_uid==1000 and not st.st_mode&0o022,'directory changed')
    manifest=json.loads(verified(SOURCE/'receipt.json',RECEIPT))
    for name,sha in manifest['original'].items():verified(DEST/name,sha)
    hashes={**manifest['out'],'test_team.py':TEST,'test_spread.py':PLACEMENT}
    if action=='install':
        old=verified(DEST/WRAPPER,ORIGINAL)
        source={n:verified(SOURCE/n,hashes[n])for n in [*EXTRA,WRAPPER]}
        need(not any(os.path.lexists(DEST/name) for name in EXTRA),'existing pool files')
        OLD.mkdir(exist_ok=True,mode=0o700)
        need(not OLD.is_symlink() and OLD.stat().st_uid==1000 and not OLD.stat().st_mode&0o077,'backup folder')
        if not os.path.lexists(OLD/WRAPPER):publish(OLD/WRAPPER,old,new=True)
        verified(OLD/WRAPPER,ORIGINAL)
        made=[]
        try:
            for n in EXTRA:
                publish(DEST/n,source[n],new=True)
                made.append(n)
            for n in made:verified(DEST/n,hashes[n])
            verified(DEST/WRAPPER,ORIGINAL)
            publish(DEST/WRAPPER,source[WRAPPER])
        except BaseException:
            if (DEST/WRAPPER).read_bytes()==old:
                for n in made:
                    verified(DEST/n,hashes[n])
                    (DEST/n).unlink()
            raise
    for n in [*EXTRA,WRAPPER]:verified(DEST/n,hashes[n])
    prior=verified(OLD/WRAPPER,ORIGINAL)
    if action=='remove':
        publish(DEST/WRAPPER,prior)
        verified(DEST/WRAPPER,ORIGINAL)
        for n in EXTRA:
            verified(DEST/n,hashes[n])
            (DEST/n).unlink()
        print('Original private matrix module restored.')
    else:print('Private matrix pool, original math kernels and backup verified.')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['check','install','remove'])
    manage(p.parse_args().action)
