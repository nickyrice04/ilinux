"""Separate, per-process DSH/Vulkan trial launcher. Leaves installed release receipts alone."""
from pathlib import Path
import fcntl, json, os, resource, stat, sys, tempfile, time, types
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import guard71 as g, vk71 as vk
LIVE=Path('/run/user/1000')
PASS=LIVE/'eyelinux-71-graphics.json'
TEST=vk.LAB/'src/dsh-test.py'
TEST_PIN='b8e0f0189cef8d372cda92524be132dcdd184b1b90d3709bc1afedb0a66e97b2'
LOCK=vk.ROOT/'reuse/session_lock.py'
LOCK_PIN='00074cda4a60de22ab0a04cdedb8b25745c581fdb984c28e234c4d2f32bdc457'
def module(path,pin):
    raw=g.file_blob(path,pin)
    obj=types.ModuleType(path.stem)
    obj.__file__=str(path)
    exec(compile(raw,str(path),'exec'),obj.__dict__)
    return obj

def runtime():
    g.need(os.geteuid()==os.getuid()==1000 and LIVE.resolve()==LIVE and LIVE.stat().st_uid==1000 and
           not LIVE.stat().st_mode&0o077 and os.environ.get('XDG_RUNTIME_DIR')==str(LIVE),'Use a normal desktop session')
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))

def expected():
    ref=json.loads(g.file_blob(vk.LAB/'reports/providers-plus.json',vk.PINS[vk.LAB/'reports/providers-plus.json']))
    results={}
    for key in ('current16k','signed16k','current4k','signed4k'):
        info={k:ref[key][k] for k in ('deviceName','driverInfo','driverVersion','deviceType','apiVersion')}
        results[key]=dict(info=info,q8=16384,vs=65536,ms=65536,task=65536)
    return results

def receipt(results):
    g.need(results==expected(),'Incomplete Vulkan qualification')
    return dict(trial=g.IMAGES[g.NEW],boot=g.field('/proc/sys/kernel/random/boot_id'),
                node=str(vk.render_node()),private=vk.selector().PIN,results=results,
                check='DSH Qwen4 fixture, local Vulkan and stock CPU limits')

def validated():
    try:
        g.identify()
        st=PASS.lstat()
        return (PASS.resolve()==PASS and stat.S_ISREG(st.st_mode) and st.st_uid==1000 and st.st_nlink==1
                and stat.S_IMODE(st.st_mode)==0o600 and st.st_size<10000 and
                json.loads(PASS.read_bytes())==receipt(expected()))
    except (OSError,RuntimeError,ValueError,TypeError,KeyError):return False

class Driver:
    """The caller supplies a completed matrix during testing or a successful boot-local receipt later."""
    def __init__(self,target,results=None):
        self.original=vk.selector()
        self.target=target
        self.results=results
        self.INDEX=self.original.INDEX
        self.BASE=self.original.BASE
        self.HOST=self.original.HOST
        self.SO=self.original.SO
    def selected(self):
        try:
            g.identify(self.target)
            vk.verify_provider(self.original)
            if self.target==g.OLD:return self.original.selected()
            if self.target!=g.NEW:return False
            return self.results==expected() if self.results is not None else validated()
        except (OSError,RuntimeError,ValueError,KeyError,TypeError):return False
    def configure(self,env,system=False):
        if system:
            return self.original.configure(env,system=True)
        g.need(self.selected(),'Exact boot, qualified driver and runtime are required')
        for k in ('VK_ICD_FILENAMES','VK_ADD_DRIVER_FILES','VK_LOADER_DRIVERS_SELECT','VK_LOADER_DRIVERS_DISABLE'):
            env.pop(k,None)
        env['VK_DRIVER_FILES']=str(self.INDEX)
        return 'Aurora 53d0ae50e04'

def dsh(driver,job):
    g.need(driver.selected() and vk.render_node().name=='renderD128','GPU routing changed')
    g.need(os.environ.get('EYELINUX_DSH_REFERENCE')!='1','Reference decoder requested')
    entry=module(vk.DSH,vk.PINS[vk.DSH])
    entry.integrity(True)
    sys.path.insert(0,str(entry.SRC))
    import dsh_engine, dsh_local, dsh_profile, dsh_http, dsh_app
    # Only this invocation receives the qualified selector. The worker checks the mapped .so itself.
    dsh_engine.drv=driver
    if job=='gui':
        import signal
        signal.signal(signal.SIGHUP,entry.stop)
        signal.signal(signal.SIGTERM,entry.stop)
        return entry.main([])
    entry.main(['--check'])
    with tempfile.TemporaryDirectory() as tmp:
        env=dsh_engine.backend_env(Path(tmp))
        g.need(env['VK_DRIVER_FILES']==str(driver.INDEX),'DSH provider selected wrong library')
    if job=='check':return
    g.need(job=='fixture','Unknown DSH test')
    g.supply()
    g.need(not dsh_local.status()['open'],'Close DSH before testing')
    test=module(TEST,TEST_PIN)
    with dsh_local.single(dsh_local.live_dir()):
        models={dsh_profile.MODEL:None}
        entry.select_reply_worker(models)
        g.need(callable(models[dsh_profile.MODEL]),'Missing Qwen worker')
        with dsh_http.host(models,idle=8) as hub:
            message,finish,calls,usage=test.collect(hub,test.post())
            g.need(message.strip()=='17' and finish=='stop' and not calls and usage['total_tokens']>2,
                   'Unexpected synthetic Qwen response')
    g.ready_stock(g.check_cpu(),limit=77)
    print('DSH Qwen4 35B answered the local fixture correctly. Model released.')

def qualify(target,model):
    runtime()
    g.identify(target)
    if target==g.NEW:
        g.supply()
        g.need(model,'The candidate requires a real model response')
        if PASS.exists():
            g.need(PASS.is_file() and PASS.resolve()==PASS,'Unexpected GPU verification file')
            PASS.unlink()
    lease=module(LOCK,LOCK_PIN)
    with lease.acquire():
        g.ready_stock(g.check_cpu())
        results=vk.probe(target)
        g.need(results==expected(),'Incomplete or unexpected GPU results')
    candidate=Driver(target,results)
    dsh(candidate,'fixture' if model else 'check')
    if target==g.NEW:
        g.identify()
        g.need(candidate.selected(),'Recheck the driver and boot')
        with tempfile.NamedTemporaryFile(dir=LIVE,delete=False) as temp:
            temp.write(json.dumps(receipt(results),sort_keys=True).encode())
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(temp.name,PASS)
        g.need(validated() and Driver(g.NEW).selected(),'Trial receipt readback')
        print('Private driver qualified only for this trial boot.')
    else:
        print('Reference checks passed. No build 71 qualification was issued.')

def launch(cli):
    runtime()
    g.identify()
    v=Driver(g.NEW)
    g.need(v.selected(),'Run the trial Vulkan and DSH qualification first')
    if cli==['dsh']:return dsh(v,'gui')
    if cli==['check']:return dsh(v,'check')
    g.need(len(cli)>1 and cli[0]=='--','Expected dsh, check or -- COMMAND')
    env=dict(os.environ)
    v.configure(env)
    os.execvpe(cli[1],cli[1:],env)

if __name__=='__main__':
    if sys.argv[1:]==['reference']:qualify(g.OLD,False)
    elif sys.argv[1:]==['reference-model']:qualify(g.OLD,True)
    elif sys.argv[1:]==['qualify']:qualify(g.NEW,True)
    else:raise SystemExit(launch(sys.argv[1:]))
