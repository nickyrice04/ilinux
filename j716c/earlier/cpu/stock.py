from pathlib import Path
import sys,statistics
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import *
def screen():
    order=[(0,0),(0,1),(0,3),(1,0),(1,1),(1,3),(2,1),(3,1),(2,3),(3,3)]
    with acquire():
        sanity()
        with Session('placement') as s:
            ref=set()
            results={}
            for block,opts in enumerate((order,order[::-1])):
                for k,p in opts:
                    s.rest(1.7,lambda x:x['C']<63)
                    r=s.run(work(k,p,18,265))
                    ref.add(r['output']['checksum'])
                    need(len(ref)==1,'different outcomes')
                    w=window(s.rows,r['begin'],r['end'])
                    results.setdefault((k,p),[]).append(r['output']['rate'])
                    print(k,p,round(r['output']['rate'],2),'GFLOP/s',w['peak'],'C',flush=True)
                    s.record(job=r,block=block)
            s.rest(4,lambda x:x['C']<60)
            s.done()
            for label,nums in results.items():print(label,round(statistics.median(nums),2))
if __name__=='__main__':
    signals()
    screen()
