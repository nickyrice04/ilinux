"""Read CPU capacity and verify effective scheduler state in single-use children only."""
from pathlib import Path
import sys,json,subprocess as sp,os,platform,re
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import benchkit as b
from benchkit import need
def child():
    scheduler=Path('/proc/self/sched').read_text()
    def field(name):
        x=re.search(r'^'+re.escape(name)+r'\s+:\s+(\d+)\s*$',scheduler,re.M)
        need(x,'missing scheduler field')
        return int(x[1])
    return dict(nice=os.nice(0),policy=os.sched_getscheduler(0),requested=field('uclamp.max'),
        effective=field('effective uclamp.max'),slice=field('se.slice')if 'se.slice'in scheduler else None,allowed=sorted(os.sched_getaffinity(0)))
def measure():
    pin=b.read(D/'aurora.json')
    release=platform.release()
    need(release=='7.3.0-1-58-ARCH','different kernel')
    mod=Path('/usr/lib/modules')/release
    cpus=Path('/sys/devices/system/cpu')
    capacities=[int((cpus/f'cpu{i}/cpu_capacity').read_text())for i in range(18)]
    need(capacities==[754]*12+[1024]*6,'CPU capacity changed')
    gov=[(cpus/f'cpufreq/policy{i}/scaling_governor').read_text().strip()for i in (0,6,12)]
    switches={k:int((Path('/proc/sys/kernel')/('sched_'+k)).read_text())for k in
       ('util_clamp_background','util_clamp_max','schedstats','energy_aware')}
    config=(mod/'config').read_text().splitlines()
    flags=('UCLAMP_TASK','UCLAMP_TASK_GROUP','ENERGY_MODEL','SCHEDSTATS','ARCH_HAS_USER_PAGE_SIZE','ARM64_16K_PAGES')
    states={k:'CONFIG_'+k+'=y'in config for k in flags}
    known={k:['/usr/bin/'+x[0],*x[1:]] for k,x in {
       'nice':['nice','-n','10'],'batch':['chrt','-b','0'],'idle':['chrt','-i','0'],
       'cap754':['uclampset','-M','754','--'],'cap755':['uclampset','-M','755','--']}.items()}
    profiles={}
    for k,cmd in dict(normal=[],**known).items():
        profiles[k]=json.loads(sp.check_output([*cmd,'/usr/bin/python3','-I','-B',__file__,'--child'],
              stdin=sp.DEVNULL,text=True,timeout=5))
    need(all(p['allowed']==list(range(18))for p in profiles.values()),'cpuset')
    need(profiles['idle']['policy']==os.SCHED_IDLE and profiles['batch']['policy']==os.SCHED_BATCH
         and profiles['nice']['nice']==10 and
         [v['effective']for v in profiles.values()]==[1024,1024,1024,754,754,755],'kernel controls')
    return dict(kernel=release,pkgbase=(mod/'pkgbase').read_text().strip(),config=b.sha(mod/'config'),
             source_reference=pin,governors=gov,page_bytes=os.sysconf('SC_PAGE_SIZE'),
             user4k_requested='user4k=on'in Path('/proc/cmdline').read_text().split(),
             flags=states,capacities=capacities,settings=switches,probes=profiles)
if __name__=='__main__':
    if sys.argv[1:]==['--child']:print(b.compact(child()))
    else:
        facts=measure()
        out=b.RUNS/'kernel.json'
        if out.exists():need(b.read(out)==facts,'reference changed')
        else:b.write(out,facts)
        print(facts['kernel'],facts['page_bytes'],{k:x['effective'] for k,x in facts['probes'].items()})
