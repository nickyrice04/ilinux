"""Run only via trial.py. Root process accepts one pinned blob, no commands or paths."""
import hashlib, os, select, signal, sys, tempfile, time
from pathlib import Path
def require(test, why):
    if not test: raise RuntimeError(why)
def write(path,data):
    with path.open("wb",buffering=0) as fp:
        require(fp.write(data)==len(data),'short sysfs write')
name='2309080000.avd'
drv=Path('/sys/bus/platform/drivers/avd')
param=Path('/sys/module/firmware_class/parameters/path')
ref=Path('/sys/module/apple_avd/refcnt')
link=Path('/sys/bus/platform/devices')/name/'driver'
file='avd-fw-v5-t2.bin'
def stage(blob):
    require(hashlib.sha256(blob).hexdigest()=='585f0a54c47078cb1c8c5928d7937dbcb99391aab53cec8f712af30c15071d5f','wrong firmware')
    require(not link.is_symlink() and ref.read_text().strip()=='0','device in use')
    require(param.read_bytes()==b'\n' and not (Path('/usr/lib/firmware/apple')/file).exists(),'non-default firmware state')
    with tempfile.TemporaryDirectory(prefix='avd-trial-',dir='/run') as tmp:
        (Path(tmp)/'apple').mkdir(mode=0o700)
        (Path(tmp)/'apple'/file).write_bytes(blob)
        target=os.fsencode(tmp)
        # A NUL-terminated empty string (not a literal newline). Check kernel echo before binding.
        write(param,b'\0')
        require(param.read_bytes()==b'\n','cannot reset search path')
        try:
            write(param,target)
            require(param.read_bytes()==target+b'\n','unexpected search path')
            write(drv/'bind',name.encode())
        finally:
            value=param.read_bytes()
            if value==target+b'\n': write(param,b'\0')
            require(param.read_bytes()==b'\n','firmware path restoration failed')
    require(link.resolve()==drv,'bind failed')
def release():
    if not link.is_symlink():return
    require(link.resolve()==drv,'unexpected driver')
    for _ in range(25):
        if ref.read_text().strip()=='0':
            time.sleep(.3)
            if ref.read_text().strip()=='0':break
        time.sleep(.2)
    else: raise RuntimeError('decoder still busy, leaving bound to avoid interrupting clients')
    write(drv/'unbind',name.encode())
    require(not link.is_symlink(),'decoder remains bound')
def main():
    os.umask(0o077)
    require(os.geteuid()==0 and os.uname().release=='7.3.0-1-58-ARCH','wrong OS or uid')
    require(b'apple,j716c' in Path('/proc/device-tree/compatible').read_bytes().split(b'\0'),'wrong machine')
    for sig in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM):
        signal.signal(sig,signal.SIG_IGN)
    require(not link.is_symlink() and param.read_bytes()==b'\n','not in baseline')
    blob=sys.stdin.buffer.read(73728)
    require(len(blob)==73728 and Path('/sys/class/power_supply/macsmc-ac/online').read_text().strip()=='1','short firmware or AC lost')
    try:
        stage(blob)
        print('bound',flush=True)
        # EOF on parent exit also releases. Hard time limit if parent stalls.
        select.select([sys.stdin.buffer],[],[],165)
    finally:
        release()
        print('released',flush=True)
if __name__=='__main__': main()
