"""Counterbalanced original and scheduled work, identical 18-worker tile and iteration budgets."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import *
def fixed():
    with acquire():
        sanity()
        with Session('fixed') as s:
            reference=set()
            for label in 'ABBABAAB':
                s.rest(3.5,lambda r:r['C']<64)
                argv=work(0,0) if label=='A' else work(3,3)
                r=s.run(argv)
                reference.add(r['output']['checksum'])
                need(len(reference)==1,'answer mismatch')
                s.rest(6.05)
                result=window(s.rows,r['begin'],r['end']+6)
                need(result['updates']>=6,'inactive meter')
                s.record(mode=label,job=r,system=result)
                print(label,'rate',round(r['output']['rate'],2),'J',round(result['J'],2),'peak',result['peak'],flush=True)
            s.rest(1,lambda r:r['C']<64)
            s.done()
if __name__=='__main__':
    signals()
    fixed()
