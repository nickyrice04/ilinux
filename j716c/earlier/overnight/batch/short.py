"""Use fewer groups per process than the Mac thermal protocol. Timings only."""
from pathlib import Path
import sys,os,statistics as st
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from experiments import need,LOG,linux,windows
from pairs import Clocked,PREFIX,BACKEND
from prefix.report import metrics,read_run

def small(s):
    f=linux.fixture_path()
    s.expected_lib=Path(os.environ['LLAMA_LIB'])/BACKEND
    s.cool(threshold=60,minimum=12)
    # Verify the prefill, independent cache, and generated selections first.
    s.job('verify',[PREFIX,f,'--smoke'],timeout=45,tail=6)
    order=[('whole','split','reuse'),('reuse','split','whole'),
           ('split','reuse','whole'),('whole','reuse','split')]
    entries={k:[] for k in order[0]}
    for block,items in enumerate(order):
        for mode in items:
            s.cool(threshold=60,minimum=10)
            name=mode+'-'+str(block+1)
            s.job(name,[PREFIX,f,mode,'2','--gate'],tail=8,timeout=60,gate=True)
            with (s.root/(name+'.out')).open() as file:
                head,jobs=read_run(file)
            result=metrics(jobs)
            need(head['mode']==mode and head['backend']=='Vulkan' and head['groups']==2 and
                 result['checked_ids']==40 and len(jobs)==1,'unexpected fixture or units')
            print(name,result['group_median_ms'],flush=True)
            entries[mode].append(result)
    keys=('group_median_ms','initial_first_token_median_ms','followup_first_token_median_ms',
          'after_first_per_token_median_ms')
    summary={k:{v:st.median(x[v] for x in r) for v in keys} for k,r in entries.items()}
    print(summary,flush=True)
    return dict(prefix=entries,medians=summary,checked_ids=480)
