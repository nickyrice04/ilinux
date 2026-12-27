"""Build a reviewable noninteractive copy of the existing CLPC experiment.

The system permits named sudo commands without granting a generic cached
session. Keep the regular tty requirement, no-password mode for all sudo
calls, the original paired workload, all health and recovery checks and the
unchanged SHA-pinned platform-guard.py from parity.
"""
import hashlib,difflib,os
from pathlib import Path
HERE=Path(__file__).resolve().parent
SRC=HERE.parents[1]/'parity/src'
SOURCE=SRC/'platform-trial.py'
PIN='9ffab9de1630c36e4ccd2b4e0c86b79ad9ed1a4eff5bd673d99fa010339e8368'
def build():
    os.umask(0o077)
    text=SOURCE.read_text()
    if hashlib.sha256(text.encode()).hexdigest()!=PIN:raise ValueError('review upstream experiment')
    patched=text
    for old,new in [
        ('HERE=Path(__file__).resolve().parent','HERE=Path(__file__).resolve().parents[2]/"parity/src"'),
        ("    sp.run([*SUDO,'-v'],check=True,timeout=120)",
         "    need(sp.check_output([*SUDO,'-n','--','/usr/bin/id','-u'],stdin=sp.DEVNULL,timeout=6)==b'0\\n','noninteractive sudo unavailable')")]:
        if patched.count(old)!=1:raise ValueError('patch')
        patched=patched.replace(old,new)
    d=HERE/'apple_trial.py'
    compile(patched,str(d),'exec')
    for path,source in [(d,patched),(HERE/'apple_trial.diff',''.join(difflib.unified_diff(
        text.splitlines(True),patched.splitlines(True),fromfile=SOURCE.name,tofile=d.name)))]:
        if path.exists():
            if path.read_text()!=source:raise ValueError('preserve existing trial')
        else:
            with path.open('x') as f:f.write(source)
if __name__=='__main__':build()
