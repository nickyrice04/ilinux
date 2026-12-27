"""Resource bounds for the 26 KiB packed check. The supervisor stays outside the child scope.

The 64 GiB machine admission check still accounts for the supervisor's own cgroup
and all parents. The private render sandbox is admitted only in a smaller scope.
No service is installed. Importing this module does not start any process.
"""
import ctypes
import os
from pathlib import Path
import re
import resource
import secrets
import signal
import stat
import sys

MIB = 1024 * 1024
BWRAP = '/usr/bin/bwrap'
SYSTEMD = '/usr/bin/systemd-run'
ROOT = Path('/sys/fs/cgroup')
UNIT = re.compile(r'eye-packed-[0-9a-f]{16}\.scope')
CONTROL = {'memory.max':2048*MIB, 'memory.high':1536*MIB,
           'memory.swap.max':0, 'pids.max':128, 'memory.oom.group':1}
RUNTIME = 12
FILE = 4*MIB
PRIVATE_TMP = {'/run': 4*MIB, '/home':4*MIB, '/tmp':16*MIB, '/dev/shm':8*MIB, '/sys':MIB}
BASE_ENV = {'PATH':'/usr/bin','LANG':'C'}
MANAGER_ENV = dict(BASE_ENV, XDG_RUNTIME_DIR='/run/user/1000',
                   DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/1000/bus')


class Refuse(ValueError):
    pass


def need(ok):
    if not ok:
        raise Refuse('missing packed-job limit')


def policy():
    return dict(cgroup=dict(CONTROL),runtime_s=RUNTIME,file_bytes=FILE,
                tmpfs=dict(PRIVATE_TMP),host_memory_check='supervisor_and_ancestors')


def small_mount(name):
    return ['--size',str(PRIVATE_TMP[name]),'--tmpfs',name]


def scope(command):
    """All arguments are supplied by watch.sandbox. No shell or environment expansion."""
    need(command[0] == BWRAP and command[-2:] == ['--','/lab/check'])
    unit = 'eye-packed-'+secrets.token_hex(8)+'.scope'
    return [SYSTEMD, '--scope', '--user', '--collect', '--quiet', '--unit='+unit,
            '-p', 'MemoryMax='+str(CONTROL['memory.max']),
            '-p', 'MemoryHigh='+str(CONTROL['memory.high']), '-p', 'MemorySwapMax=0',
            '-p', 'TasksMax='+str(CONTROL['pids.max']), '-p', 'OOMPolicy=kill',
            '-p', 'RuntimeMaxSec='+str(RUNTIME)+'s', '--',
            '/usr/bin/python3', '-IB', str(Path(__file__).resolve()), unit, str(os.getpid()),
            *map(str,command)]


def read(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
    with os.fdopen(fd,'rb',buffering=0) as f:
        need(stat.S_ISREG(os.fstat(fd).st_mode))
        raw=f.read(4097)
        need(0<len(raw)<=4096 and not f.read(1))
        return raw.decode('ascii').strip()


def verify(unit):
    """Require actual leaf controls on cgroup v2. An environment flag proves nothing."""
    need(os.getuid()==os.geteuid()==1000 and UNIT.fullmatch(unit))
    group=read('/proc/self/cgroup')
    need(group.startswith('0::/') and '\n' not in group)
    rel=Path(group[4:])
    need(not rel.is_absolute() and '..' not in rel.parts and rel.name==unit)
    folder=ROOT/rel
    need(folder.resolve()==folder)
    need(read(folder/'cgroup.procs')==str(os.getpid()))
    observed={}
    for name,bound in CONTROL.items():
        raw=read(folder/name)
        need(raw.isascii() and raw.isdecimal())
        value=int(raw)
        if bound in (0,1):
            need(value==bound)
        else:
            need(0<value<=bound)
        observed[name]=value
    need(observed['memory.high']<=observed['memory.max'])
    return observed


def cap(which,n):
    soft,hard=resource.getrlimit(which)
    value=min([n]+[x for x in (soft,hard) if x!=resource.RLIM_INFINITY])
    resource.setrlimit(which,(value,value))


def files():
    cap(resource.RLIMIT_CORE,0)
    cap(resource.RLIMIT_FSIZE,FILE)


def prepare(unit,parent):
    """Verify the parent and scope, without any application or device access."""
    need(sys.flags.isolated and sys.flags.dont_write_bytecode)
    need(parent.isdecimal() and int(parent)>1)
    # systemd-run --scope execs the foreground command. Stop on a lost supervisor.
    need(ctypes.CDLL(None).prctl(1,signal.SIGKILL,0,0,0)==0)
    need(os.getppid()==int(parent))
    return verify(unit)


def enter(unit,parent,command):
    """Verify again in the actual process just before entering the private render sandbox."""
    prepare(unit,parent)
    need(command[0]==BWRAP and command[-2:]==['--','/lab/check'])
    need(command.count('--dev-bind')==1 and command.count('/lab/check')==2)
    node=command[command.index('--dev-bind')+1]
    binary=command[command.index('/lab/check')-1]
    need(re.fullmatch(r'/dev/dri/renderD[0-9]+',node) and Path(binary).is_absolute())
    # Reconstruct all mounts, flags, and the exact ICD, including flag order.
    from shape import watch
    need(command==watch.sandbox(Path(binary),Path(node)))
    files()
    need(os.getppid()==int(parent))
    os.execve(BWRAP,command,BASE_ENV)


if __name__=='__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    try:
        enter(sys.argv[1],sys.argv[2],sys.argv[3:])
    except (ValueError,IndexError,OSError,OverflowError,KeyError):
        sys.exit(125)
