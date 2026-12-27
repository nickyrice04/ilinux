"""Read-only installation check. No model load, credential access or device change."""
import hashlib,json,os,stat,subprocess as sp,sys
from pathlib import Path
here=Path(__file__).resolve().parent
project=here.parent
home=Path.home()
sys.path[:0]=[str(project/'qwen'),str(here)]
import verified
from verified import require
import input_check,kernels

def fingerprint(path):
    st=path.lstat()
    require(st.st_uid==os.getuid() and stat.S_ISREG(st.st_mode) and not st.st_mode&0o022,
            'unexpected file mode or owner on '+path.name)
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def gather():
    require(project==home/'Projects/eyelinux','different project folder')
    verified.check()
    kernels.check()
    paths={}
    for folder,cmd in (('qwen','eyelinux-qwen'),('reuse','eyelinux-complete'),('away','eyelinux-away'),
                       ('dim','eyelinux-dim'),('auto','eyelinux-auto'),('dim','eyelinux-dim.service')):
        source=project/folder/cmd
        unit=cmd.endswith('.service')
        dest=home/('.config/systemd/user' if unit else '.local/bin')/cmd
        require(fingerprint(source)==fingerprint(dest),'different installed '+cmd)
        if not unit:require(os.access(dest,os.X_OK),'missing execute permission on '+cmd)
        paths[cmd]=fingerprint(dest)
    for base,globs in [('qwen',['*.py']),('away',['away.py','listen','input.c']),('dim',['*.c','*.h']),
                       ('reuse',['complete','complete.cpp','*.h','local.py','session_lock.py'])]:
        for pat in globs:
            for p in sorted((project/base).glob(pat)):
                paths[str(p.relative_to(project))]=fingerprint(p)
    for lib in (kernels.DLL,kernels.ORDER,kernels.TAPE):
        paths[lib.name]=fingerprint(lib)
    return {'revision':verified.REV,'model_receipt':fingerprint(verified.MARKER),'files':paths}

def health():
    s=sp.check_output(['/usr/bin/systemctl','--user','show','eyelinux-dim.service',
        '-p','ActiveState','-p','SubState','-p','ConditionResult','-p','UnitFileState'],timeout=5).decode()
    require(dict(r.split('=',1)for r in s.splitlines())==
            {'ActiveState':'active','SubState':'running','ConditionResult':'yes','UnitFileState':'enabled'},
            'check dimmer at login')
    require(input_check.collect()==json.loads((here/'results/trackpad-before.json').read_bytes()),
            'pointer or display changed since the trial')

def main(args):
    health()
    actual=gather()
    if args==['--print']:
        print(json.dumps(actual,sort_keys=True,indent=2))
        return
    require(not args,'usage: installation.py [--print]')
    expected=json.loads((here/'results/installed.json').read_bytes())
    require(actual==expected,'installed files have changed since the recorded check')
    print('Installed commands, service, pointer settings, model receipt, decoder and libraries match.')
if __name__=='__main__':
    try:main(sys.argv[1:])
    except (OSError,ValueError,RuntimeError) as e:raise SystemExit(str(e))
