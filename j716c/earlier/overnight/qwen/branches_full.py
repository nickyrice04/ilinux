"""The measured Mac schedule and public fixture with the validated Linux decoder."""
from pathlib import Path
import time,sys,contextlib
sys.path.insert(0,str(Path(__file__).resolve().parent))
from replay import check,MODEL,digest,ROOT,REV,create,require,cool,version,mx,emit
sys.path.insert(0,str(ROOT/'benchmarks/match'))
import branches as b

def main(mode,folder,variant):
    check()
    require(Path(folder)==MODEL and mode=='gpu','verified GPU model')
    began=b.now()
    # Keep the original analysis schema and log additional backend metadata separately.
    with contextlib.redirect_stdout(sys.stderr):
        net,codec=create(mode,variant,'branches')
    try:
        document,qs,answers=b.fixture()
        require(digest([document,qs,answers])==b.FIXTURE,'document changed')
        rows,common=b.prepare(codec,document,qs,net.budget,12)
        require(len(common)==1050 and [len(r) for r in rows]==[1079]*4,'shape drift')
        emit(type='config',runtime=version('mlx-omarchy') or version('mlx'),
             mlx_lm=version('mlx-lm'),revision=REV,lexical='mmap',fixture=b.FIXTURE,
             rounds=8,priority=True,load_ns=b.now()-began,active_bytes=mx.get_active_memory(),
             submit_every=net.submit_every,backend='omarchy-vulkan',variant=variant)
        cool(mode,6)
        b.run_group(net,mx,codec,rows,common,answers,1,[0,1,2,3],'warm')
        for rep in range(8):
            order=[(i+rep)%4 for i in range(4)]
            for width in b.schedule(rep,True):
                cool(mode,23)
                b.run_group(net,mx,codec,rows,common,answers,width,order,rep)
        emit(type='complete',groups=32,verified_tokens=640,verified_stops=128)
    finally:
        net.reset()
        net.lex.close()
if __name__=='__main__':main(*sys.argv[1:])
