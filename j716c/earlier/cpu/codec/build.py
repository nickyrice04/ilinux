from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from lab import *
if __name__=='__main__':
    signals()
    kind=sys.argv[1]
    need(kind in ('native','lto','train','pgo','pgo-vec','vec','vec-lto'),'unknown build')
    def check(args,x):need(x==dict(built=kind),'unexpected build')
    with acquire():
        sanity()
        with Session('xbuild')as s:
            r=s.run(['/usr/bin/bash',str(HERE/'build.sh'),kind],timeout=210,validator=check)
            s.record(job=r)
            s.rest(.5,lambda q:q['C']<64)
            s.done()
            print(kind,'build',round(r['end']-r['begin'],2),'s peak',max(v['C'] for v in s.rows))
