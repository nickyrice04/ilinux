"""Local J716c MLX preflight and workload controller. All model execution stays offline."""
from pathlib import Path
import os, re, signal, sys, time, json
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
sys.path.insert(0,str(HERE.parents[1]/'qwen'))
import verified
from experiments import g,LOG,RAW,need,save,panel,linux,windows
from measure import Session,interrupted
MODEL=g.ROOT/'build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp'
MLX=g.ROOT/'benchmarks/eyelinux'
Q=MLX/'qwen4'
from service import environment,python,resources
def spec(mode,task):
    jobs={'conv':[HERE/'conv.py'],'join':[HERE/'join.py'],'probe':[HERE/'probe.py',mode], 'unit':[Q/'test_network.py','-v'],
          'audit':[HERE.parents[1]/'qwen/verified.py','--full'],
          'test-codec':[Q/'test_codec.py','-v'], 'operators':[HERE/'ops.py',mode],
          'fixture':[MLX/'engine.py',LOG/'moe8']+(['--cpu'] if mode=='cpu' else []),
          'gather':[Q/'gather/bench.py',LOG/'eye-native','--reps','5'],
          'operators-long':[HERE/'ops.py',mode,'long'],
          'fp32-reference':[HERE/'reference.py',mode,'accurate'], 'reference':[HERE/'reference.py',mode], 'tune':[HERE/'tune.py',mode],
          'fp32-ops':[HERE/'ops.py',mode,'accurate'], 'operators-batch':[HERE/'ops.py',mode,'batch'],
          'wide':[HERE/'sample.py',mode,MODEL,'wide'],
          'serial':[HERE/'sample.py',mode,MODEL,'serial'],
          'native':[HERE/'sample.py',mode,MODEL,'native'],
          'gpu-quality':[Q/'run.py',MODEL,'--quality','--quality-rest','6'],
          'short':[HERE/'sample.py',mode,MODEL]}
    if task=="order-test" and mode=="gpu":return [HERE.parent/"order/bench.py"]
    if task in ('q8-test','q8-speed') and mode=='gpu':return [HERE.parent/'q8/bench.py',task.split('-')[1]]
    custom=re.fullmatch(r'r-(smoke|short|text|one|four|all|doc|long|quality|boundary|pilot|batch|resume|submit|gates|delta|fill|divide|stack|blend|project|projection|logits|route|packed|burst|power|energy|paced|expense|stages|trace|routing|affinity|screen)-([bngdjfmlzkcvxyutaoi]w?(?:0|1|2|4|8|16)(?:p(?:0|1|2|4|8|16)[hq]?)?)',task)
    if custom:return [HERE/'replay.py',mode,MODEL,*custom.groups()]
    full=re.fullmatch(r"r-branches-([xiao][124]p[124])",task)
    if full:return [HERE/"branches_full.py",mode,MODEL,full[1]]
    grouped=re.fullmatch(r'r-(inventory|compare|first|cancel)-([bngdjfmlzkcvxyutaoi]w?(?:0|1|2|4|8|16)(?:p(?:0|1|2|4|8|16)[hq]?)?)',task)
    if grouped:return [HERE/'groups.py',mode,MODEL,*grouped.groups()]
    return jobs[task]
def run(mode,task,label):
    dest=RAW/f'{label}-{mode}-{task}'
    cmd=spec(mode,task)
    if MODEL in cmd:
        verified.check()
        began=time.monotonic()
        while resources(mode)>=61:
            need(time.monotonic()-began<160,'preflight cooldown timeout')
            time.sleep(1)
        resources(mode,True)
    before,_=linux.ready(150)
    env=environment(mode,dest)
    if re.search(r"-[ai][0-9]",task):env["MLX_OMARCHY_ENABLE_COMPILE"]="1"
    route=re.match(r"^tile([124])t(32|64|96|128)-",label)
    if route:env.update(EYE_TILE=route[1],EYE_THRESHOLD=route[2])
    if label.startswith("fusion-"):env["EYE_FUSION"]="1"
    if label.startswith("nowave-"):env["MLX_OMARCHY_WAVE_SCHED"]="0"
    if label.startswith("wave-"):env["MLX_OMARCHY_WAVE_SCHED"]="1"
    if label.startswith('coop-') and mode=='gpu':env['MLX_OMARCHY_GATHER_QMM_COOPMAT16']='1'
    budget=re.match(r'^w(2500|5000|10000|15000|20000|40000|60000|80000)-',label)
    if budget and mode=='gpu':env['MLX_OMARCHY_BATCH_WORK']=budget[1]
    if label.startswith('timeline-') and mode=='gpu':
        # The wheel's own host timeline. Keep diagnostics separate from measurements.
        need(task in ('short','r-short-b4','r-short-b0','r-short-d4'),'timeline size')
        env.update(MLX_OMARCHY_STEP_TIMELINE=str(dest/'timeline.jsonl'),
                   MLX_OMARCHY_STEP_TIMELINE_CAP='120000',
                   MLX_OMARCHY_TAPE_CENSUS=str(dest/'census.log'),MLX_OMARCHY_FOLD_TIMING='1')
    meter=[sys.executable,'-I','-B',g.MATCH/'linux_meter.py','--count','0','--interval-ms','250']
    with interrupted(),Session(dest,meter,deadline=time.time()+1800,interval_ms=250) as s:
        s.mark('env',**before)
        s.mark('plan',name=task,runtime=mode)
        s.cool(threshold=62,minimum=4)
        argv=[python(mode),'-I','-B','-u','-X','faulthandler',*cmd]
        if label.startswith('debug-') and (task=='fixture' or task.startswith('operators')):
            argv=['/usr/bin/gdb','-nx','-q','--batch','-iex','set debuginfod enabled off',
                  '-iex','set auto-load off','-ex','set disable-randomization off',
                  '-ex','set print thread-events off','-ex','run','-ex','bt 15',
                  '-ex','thread apply all bt 4','--args',*argv]
        s.job('branches' if task.startswith('r-branches-') else 'check',argv,timeout={'probe':70,'unit':130,'fixture':340,'operators':160}.get(task,1200),tail=6,env=env)
        s.wait(2)
        after=linux.qualify()
        need(after==before,'power policy changed')
        s.mark('env',**after)
    jobs=windows.report(dest)
    conditions=panel(dest)
    save(dest,{'jobs':jobs,'conditions':conditions})
    print(mode,task,'completed',round(next(iter(jobs.values()))['seconds'],3),'s',conditions)
def main(mode,task,label):
    need(mode in ('cpu','gpu') and re.fullmatch('[a-z0-9-]{1,35}',label),'unknown environment or label')
    real=MODEL in spec(mode,task)
    name=f'{label}-{mode}-{task}'
    need(not (RAW/name).exists(),'choose a fresh output')
    with g.lock(),(LOG/f'{name}.trace').open('x') as trace:
        more=(lambda:resources(mode)) if real else None
        g.run([sys.executable,'-I','-B',__file__,'_worker',mode,task,label],trace,more)
if __name__=='__main__':
    import resource
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    os.umask(0o077)
    def stop(*args):raise SystemExit(143)
    for sig in (signal.SIGTERM,signal.SIGHUP):signal.signal(sig,stop)
    if sys.argv[1]=='_worker':
        with linux.exclusive():run(*sys.argv[2:])
    else:main(*sys.argv[1:])
