#!/usr/bin/python3 -IB
"""Opt into the verified native x264 build for this invocation of system FFmpeg."""
import hashlib,os,stat,sys
from pathlib import Path

LOADER='/lib/ld-linux-aarch64.so.1'
FFMPEG=Path('/usr/bin/ffmpeg')
LIB=Path(__file__).resolve().parent/'selected'
SONAME='libx264.so.165'
CHECK={
    FFMPEG:'fc5db7b88a2a96e9a9036fbc9533d8b3ec16abbc31526b285e996ae1d81b9fcd',
    Path('/usr/lib')/SONAME:'5b9b05904ffcd5900f335c371d1a1563e7e0e60995ba15940dccf1415f6d896b',
    LIB/SONAME:'72bc3e6e2cc2b09a0a5d3df75568c906d0000dcee3dd77090dcbf34c5ad8f4f4',
}
def verified_argv():
    if os.getuid()==0 or os.geteuid()!=os.getuid():raise RuntimeError('run as the ordinary desktop user')
    if os.environ.get('LD_PRELOAD') or os.environ.get('LD_AUDIT') or os.environ.get('LD_LIBRARY_PATH'):
        raise RuntimeError('custom loader environment')
    if sorted(p.name for p in LIB.iterdir())!=[SONAME] or LIB.is_symlink():
        raise RuntimeError('unexpected library directory')
    for p in [LIB,LIB/SONAME]:
        x=p.lstat()
        if x.st_uid!=os.getuid()or x.st_mode&0o022 or p.is_symlink():raise RuntimeError('unexpected ownership')
    for name,h in CHECK.items():
        if not stat.S_ISREG(name.stat().st_mode) or hashlib.sha256(name.read_bytes()).hexdigest()!=h:
            raise RuntimeError('software update or unexpected file '+name.name)
    return [LOADER,'--library-path',str(LIB),str(FFMPEG)]

def allowed_cpus():
    if (os.uname().machine!='aarch64' or
        b'apple,j716c' not in Path('/proc/device-tree/compatible').read_bytes().split(b'\0')):
        raise RuntimeError('efficient mode is for J716c')
    selected=os.sched_getaffinity(0).intersection(range(12))
    if not selected:raise RuntimeError('no compatible CPUs available')
    return selected

def main(args):
    efficient=args[:1]==['--efficient']
    if efficient:args=args[1:]
    argv=verified_argv()
    if efficient:
        cpus=allowed_cpus()
        os.sched_setaffinity(0,cpus)
        if os.sched_getaffinity(0)!=cpus:raise RuntimeError('CPU assignment changed')
    if args==['--check']:
        import subprocess
        got=subprocess.check_output(argv[:-1]+['--list',argv[-1]],timeout=5)
        if f'{SONAME} => {argv[2]}/{SONAME} '.encode()not in got:raise RuntimeError('unexpected x264 resolution')
        print('Verified system FFmpeg and the isolated native x264 library.')
        if efficient:print('Efficient mode, CPUs',','.join(map(str,sorted(cpus))))
        return
    os.execv(LOADER,argv+args)
if __name__=='__main__':
    try:main(sys.argv[1:])
    except (ValueError,RuntimeError,OSError) as e:sys.exit('Private codec unavailable. Use /usr/bin/ffmpeg. '+str(e))
