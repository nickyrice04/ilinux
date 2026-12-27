"""AB/BA and all three-way permutations of the 120 Hz workload under the normal guards."""
import os,statistics,subprocess as sp
from experiments import LOG,need,windows,pace_report,digest

def run(s,workers,smoke_only=False):
    root=LOG/'pace'
    sp.run(['sha256sum','--status','-c',root/'groups.sha256'],check=True,timeout=3)
    binaries={'A':root/'ordered/pace','B':root/'group/pace','C':root/'recorded/pace'}
    s.mark('builds',bins={k:digest(p) for k,p in binaries.items()},workers=workers,
           labels=['independent-submit','one-submit','one-submit-reuse-recording'])
    cases=[]
    for mode in 'ABC':
        cases.append((mode,True))
    if not smoke_only:
        for order in ['ABC','BCA','CAB','CBA','ACB','BAC']:
            for mode in order:cases.append((mode,False))
    data=[]
    for i,(mode,smoke) in enumerate(cases):
        s.cool(threshold=60,minimum=6)
        name=('warm' if smoke else 'run')+'-'+mode+'-'+str(i)
        env=os.environ.copy()
        env.pop('EYELINUX_TEST_PREFIXES',None)
        if smoke and mode!='A':env['EYELINUX_TEST_PREFIXES']='1'
        seconds=2 if smoke else 10
        s.job(name,[binaries[mode],str(seconds),str(workers),'default','4'],timeout=30,tail=6,env=env)
        head,records,final=pace_report.validate(windows.read(s.root/(name+'.out')))
        need(head['workers']==workers and head['chains']==4 and head['backend']=='vulkan'
             and head['seconds']==seconds and head['policy']=='default','changed plan')
        if smoke and mode!='A':
            need(b'All five prefixes and immediate reuse verified' in (s.root/(name+'.err')).read_bytes(),
                 'preflight did not exercise cancellation')
        data.append(dict(name=name,mode=mode,smoke=smoke,rate=final['blocks']*1e9/final['elapsed_ns'],
                         serviced=final['serviced'],miss=final['miss'],skipped=final['skipped'],
                         response_us=final['response_us'][2],wake_us=final['wakeup_us'][2],
                         host_us=final['gpu_host_us'][2]))
    med={}
    if not smoke_only:
        for mode in 'ABC':
            selected=[r for r in data if not r['smoke'] and r['mode']==mode]
            need(len(selected)==6,'incomplete order')
            med[mode]={k:statistics.median(x[k] for x in selected) for k in ('response_us','wake_us','host_us','rate')}
            med[mode].update({k:sum(x[k] for x in selected) for k in ('miss','skipped','serviced')})
        print(med,flush=True)
    return dict(workers=workers,summary=med,observations=data)
