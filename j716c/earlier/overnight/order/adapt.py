"""Specialized prefill scheduling. Projection, accumulation and combination order stay fixed."""
from pathlib import Path
import sys,hashlib
from schedule import prepare,apply,expert
from verified import LAB,require
HERE=Path(__file__).resolve().parent

def load():
    path=LAB/'order/eye_order.so'
    for p,line in zip((path,HERE/'routes.comp',HERE/'compile.py'),
                      (path.parent/'candidate.sha256').read_text().splitlines(),strict=True):
        require(not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==line.split()[0],
                'prefill extension checksum')
    sys.path.insert(0,str(path.parent))
    import eye_order
    require(Path(eye_order.__file__).resolve()==path,'wrong module')
    return eye_order.gather,hashlib.sha256(path.read_bytes()).hexdigest()

