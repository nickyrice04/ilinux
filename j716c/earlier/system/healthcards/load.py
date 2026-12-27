"""Pinned sources and patched text, in memory only. Shares no code with releaseaudit/compose.py."""
import hashlib,re,types
from pathlib import Path
HERE=Path(__file__).resolve().parent
SUMMIT=HERE.parents[1]
HEALTH='summit/eyelinux/src/health.py'
PINS={
    'eyelinux/src/health.py':'c5979a3ce70b57927872c1b9d46acce28b902bcd95f344cbe2519b3836519a7e',
    'system/releaseaudit/combined.patch':'d467f9f1f40a7e7122f2a58f2e6af3f5f8d8b7c6d0b8f6ef4416ca7532807a06',
    'system/audiochange/candidate/health.diff':'9f1b762cbbf1fea02ca2582a482ee0d5d008cce895ffa314dbcf7b6218e20ca3',
    'eyelinux/tests/test_deploy.py':'3e2df3f663fcb9950e67fbdc82221441f749e9f7a4948ac2993dfd19d784139c',
    'ane/devices/m2m-rule/m2m_rule.py':'e6ceaf4bd780681dadba4e868c3f9b53d4d2ca0e34b9e84128a517c9eb3dc019',
    'ane/devices/readiness.py':'8617e0b5daafb4803fa599bc4b61339365679ffdaf983b959118bcd727141c85',
}

def read(name):
    raw=(SUMMIT/name).read_bytes()
    if name in PINS and hashlib.sha256(raw).hexdigest()!=PINS[name]:raise ValueError(name+' changed, review first')
    return raw.decode()

def patched(text,patch,target):
    """Apply one file's hunks at their exact line numbers. No fuzz and no offsets."""
    old,new,at,active,left,right=text.splitlines(True),[],0,False,0,0
    for line in patch.splitlines(True):
        if left or right:
            kind,body=line[0],line[1:]
            left-=kind!='+';right-=kind!='-'
            if not active:continue
            if kind!='+':
                if old[at]!=body:raise ValueError(f'line {at+1} differs')
                at+=1
            if kind!='-':new.append(body)
        elif line.startswith('+++ '):active=line.split()[1] in ('b/'+target,'b/'+target.removeprefix('summit/'))
        elif m:=re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@',line):
            left,right=int(m[2] or 1),int(m[4] or 1)
            if active:
                new+=old[at:int(m[1])-1];at=int(m[1])-1
                if len(new)!=int(m[3])-1:raise ValueError('hunk position')
    if left or right:raise ValueError('short patch')
    return ''.join(new+old[at:])

def module(text,name='health',path='unused.py'):
    m=types.ModuleType(name);m.__file__=path
    exec(compile(text,name+'.py','exec'),m.__dict__)
    return m
