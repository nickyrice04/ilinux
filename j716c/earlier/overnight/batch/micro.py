"""Guarded native b10280 trial. Always verify the same IDs before timing."""
from pathlib import Path
import os,sys,statistics as st
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from experiments import LOG,need,linux,windows,digest,ORDER
from pairs import BACKEND
from prefix.fork_report import header,validate

def screen(s,variant=None,mode='four'):
    model=linux.fixture_path()
    options={k:LOG/'micro'/str(k)/'llama-prefix' for k in (512,1024,2048)}
    if variant is None:
        tags=[512,1024,2048,2048,1024,512]
        verify=[512,1024,2048]
    else:
        need(variant in (1024,2048),'wrong setting')
        tags=[512 if k=='A' else variant for k in ORDER]
        verify=[512,variant]
    s.expected_lib=Path(os.environ['LLAMA_LIB'])/BACKEND
    s.mark('inputs',hashes={str(k):digest(v) for k,v in options.items()},mode=mode)
    for k in verify:
        s.cool(threshold=60,minimum=10)
        name='verify-'+str(k)
        s.job(name,[options[k],model,'--fork-check'],tail=6,timeout=60)
        h,=windows.read(s.root/(name+'.out'))
        header(h,'check','Vulkan')
    results=[]
    for i,k in enumerate(tags,1):
        s.cool(threshold=60,minimum=8)
        name=f'run-{k}-{i}'
        s.job(name,[options[k],model,'--fork',mode,'--gate'],gate=True,tail=6,timeout=60)
        groups=validate(windows.read(s.root/(name+'.out')),mode,'Vulkan')
        complete=[max(g['total_ns'])/1e6 for g in groups]
        rec=dict(name=name,ubatch=k,first=st.median(g['first_ns'][0] for g in groups)/1e6,
                 complete=st.median(complete),worst=max(complete))
        print(rec,flush=True)
        results.append(rec)
    return dict(results=results,checked_ids=len(tags)*160,cancellations=16*len(verify),mode=mode)
