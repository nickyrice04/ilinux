"""Candidate repair for a damaged startup cache, so the normal Blender removal works again.

A library function only. It has no command line and does nothing on import. It rebuilds the caches the
staged installer makes, from the installed scripts, and keeps the result only if the whole tree then
matches the saved receipt. Otherwise it puts every file back. Needs the Python format that built them.
"""
import importlib.util as u,marshal,os,sys,tempfile
from pathlib import Path
def expected(usr):
    if u.MAGIC_NUMBER!=(3627).to_bytes(2,'little')+b'\r\n' or sys.flags.optimize or sys.pycache_prefix:
        raise RuntimeError('This needs unmodified Python 3.14')
    base=usr/'share/blender/scripts'
    for folder in ('startup','presets/keyconfig'):
        for p in sorted((base/folder).rglob('*.py')):
            source=p.read_bytes()
            code=compile(source,str(p),'exec',dont_inherit=True,optimize=0)
            yield Path(u.cache_from_source(str(p))),u.MAGIC_NUMBER+(3).to_bytes(4,'little')+u.source_hash(source)+marshal.dumps(code)
def put(path,data):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.repair-')
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data);f.flush();os.fchmod(fd,0o600);os.fsync(fd)
        os.replace(tmp,path)
    except BaseException:
        os.unlink(tmp);raise
def repair(usr,want,inventory):
    """usr is the installed folder, want the parsed receipt, inventory the installer's own function."""
    if inventory(usr)==want:return 0
    saved=[]
    try:
        for path,data in expected(usr):
            if path.is_symlink() or not path.parent.is_dir():raise RuntimeError('Unexpected cache path')
            old=path.read_bytes() if path.exists() else None
            if old==data:continue
            saved.append((path,old));put(path,data)
        if not saved or inventory(usr)!=want:raise RuntimeError('More than the startup cache changed. Nothing repaired')
    except BaseException:
        for path,old in reversed(saved):
            if old is None:path.unlink(missing_ok=True)
            else:put(path,old)
        raise
    return len(saved)
