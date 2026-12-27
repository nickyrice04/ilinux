"""Run deterministic translated CPU work or checked off-screen GPU submissions.
No Steam, Wine, Proton, foreign user files, live windows or account access.
"""
from pathlib import Path
import sys,json,math,statistics as st
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
import study
from study import b,need
sys.path.insert(0,str(D.parent.parent))
from gains.graphics import build
import mixed
BIN=build.BIN
BOX=BIN/'pkg/box64/usr/bin/box64'
QEMU=Path('/usr/bin/qemu-x86_64-static')
LOADER='/usr/share/vulkan/icd.d/asahi_icd.aarch64.json'
GPU='/dev/dri/renderD128'
TAG='port'
VARIANTS={'box':'x64','box-avx':'avx','box-sse':'sse','qemu':'x64','arm':'arm','qemu-sse':'sse'}
def identity():
    meta=b.read(BIN/'ports.json')
    need(meta['build']==b.sha(build.__file__)and meta['inputs']==build.inputs() and
         meta['flags']==build.ARCHES and all(b.sha(BIN/k)==v for k,v in meta['outputs'].items()),
         'input programs')
    need(b.sha(BOX)==b.read(BIN/'pkg/box64/verified.json')['files']['usr/bin/box64'],'emulator')
    paths=[str(BOX),str(QEMU),'/usr/bin/bwrap','/usr/lib/libc.so.6','/usr/lib/libvulkan.so.1',LOADER,
           '/usr/lib/libvulkan_asahi.so']
    return dict(programs=b.sha(BIN/'ports.json'),native={k:b.sha(k) for k in paths})
def sandbox(label,gpu):
    variant=VARIANTS.get(label)
    if label=='ordered':
        need(gpu,'Vulkan-linked')
        src=mixed.ROOT/'ordered/pace'
    else:
        need(variant and not (gpu and label.startswith('qemu')),'unsupported test')
        src=BIN/('pace-'+variant+('-vulkan'if gpu else '-cpu'))
    args=['/usr/bin/bwrap','--unshare-all','--new-session','--die-with-parent','--ro-bind','/usr','/usr',
          '--symlink','usr/lib','/lib','--symlink','usr/bin','/bin','--ro-bind',src,'/pace',
          '--proc','/proc','--dev','/dev','--tmpfs','/tmp','--chdir','/tmp','--clearenv']
    env=dict(PATH='/usr/bin',HOME='/tmp',LANG='C')
    run=['/pace']
    if gpu:
        args+=['--ro-bind','/sys','/sys','--dev-bind',GPU,GPU,'--dir','/tmp/runtime']
        env.update(VK_DRIVER_FILES=LOADER,XDG_RUNTIME_DIR='/tmp/runtime',XDG_CACHE_HOME='/tmp')
    else:
        # Omarchy's translator queries lscpu to build its synthetic CPU view.
        for sub in ('cpu','node'):
            path='/sys/devices/system/'+sub
            if Path(path).is_dir():args+=['--ro-bind',path,path]
    if label.startswith('box'):
        args+=['--ro-bind',BOX,'/box64']
        env.update(BOX64_NOBANNER='1',BOX64_LOG='0')
        run=['/box64','/pace']
    elif label.startswith('qemu'):
        args+=['--ro-bind',build.LIB,'/amd/lib/x86_64-linux-gnu',
               '--ro-bind',build.LIB/'ld-linux-x86-64.so.2','/amd/lib64/ld-linux-x86-64.so.2']
        run=[QEMU,'-L','/amd','/pace']
    for k,v in env.items():args+=['--setenv',k,v]
    return list(map(str,[*args,*run]))
def spec(label,p):
    cmd=sandbox(label,bool(p['chains']))+[str(p['seconds']),str(p['workers']),'default',str(p['chains'])]
    return dict(label=label,command=cmd,allow_err=True)
def assess(job,p):
    h,parts,z=mixed.pace_report.validate([json.loads(q)for q in job['value'].splitlines()])
    if p['chains']==4:mixed.gpu_progress(z,parts)
    start=h['begin_ns']/1e9
    end=start+z['elapsed_ns']/1e9
    need(job['begin']<=start<end<=job['end'] and h['seconds']==p['seconds'] and h['workers']==p['workers']
         and h['policy']=='default' and h['chains']==p['chains'] and h['backend']==('vulkan'if p['chains']else'cpu')
         and z['miss']+z['skipped']+z['serviced']-z['miss']==120*p['seconds'],'service check')
    return dict(check=[h['cpu_checks'],h['gpu_checks']],prepare_s=start-job['begin'],
        rate=z['blocks']/(end-start),blocks=z['blocks'],chains=z['chains'],
        on_time=z['serviced']-z['miss'],late=z['miss'],skipped=z['skipped'],
        p50_ms=z['response_us'][0]/1e3,p99_ms=z['response_us'][2]/1e3,
        p99_wake=z['wakeup_us'][2]/1e3,maximum_ms=z['response_us'][3]/1e3,
        gpu99_ms=z.get('gpu_host_us',[0]*4)[2]/1e3)
def evaluate(job,s,p):
    need(not job['err'],'diagnostic '+job['err'][:256])
    return assess(job,p)
def plan(name):
    record=b.read(D/'ports.json')[name]
    choices=record['labels']
    order=study.design(choices,record.get('repeat',1),limit=record.get('limit'))
    return dict(name=name,inputs=identity(),order=order,base=choices[0],window=record['window'],
                seconds=record['seconds'],workers=record['workers'],chains=record['chains'],temperature=55)
if __name__=='__main__':study.cli()
