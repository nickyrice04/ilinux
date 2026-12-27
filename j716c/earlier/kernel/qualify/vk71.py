"""Bounded, local graphics and compute qualification. No global ICD configuration."""
import os, sys, json, subprocess, tempfile, time, signal, stat, re, math, types, resource
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import guard71 as g
ROOT=HERE.parents[1]
LAB=ROOT/'parity'
LAYERS=LAB/'bin/sys/vulkan-validation-layers'
MESH=LAB/'bin/mesh'
TOOL=ROOT/'gains/bin/pkg/vulkan-tools/usr/bin/vulkaninfo'
USR=LAB/'bin/userpages'
DISTRIBUTION=Path('/usr/lib/libvulkan_asahi.so')
SELECTOR=ROOT/'qwen/driver_choice.py'
PRIV=Path('/home/omarchy/.local/share/eyelinux/parity-vulkan-53d0ae50e04')
DSH=Path('/home/omarchy/.local/bin/eyelinux-dsh')
BOOK=PRIV.parent/'parity-dsh/files.json'
PINS={
    SELECTOR:'a7d10d03faa9d9227ae4c623432afe4da8c691fc0b3abc8767da0b65a2b7be83',
    DSH:'c9b4e833e65c3850d51fd42338e1a7d30d37e0739487a6da95b49f8f7bc2c28c',
    BOOK:'71509138c00e89ca3e3247525f7f8bebeaf5f634443c146b18c72fd0430ad72e',
    MESH/'build.json':'324f1a87efe5f3c976cef7bcd879d259a04e00198e2dcf9e1e6972f075bb070e',
    USR:'22d6b6e3554eab39f247404de0a882bd59bc3e4707e8ec30d9a334a8070ea1c3',
    LAYERS/'verified.json':'8ed58db380c49a66a15502124f4c135a40cb23407f1d761de2a1c044ba0f3318',
    TOOL:'734844a3687dca6fef9a8967090680e402aafb0094ed2bce0297db4bee1dd282',
    LAB/'reports/providers-plus.json':'50044005e537c031031591d02aac9caf1d3263941bce5bbce4dbf17c8fda3bb7',
    HERE/'probe/check':'c3ef5245bbca3c84b099a9ce0dc2e9d76c7c1bc7ce83ccbc728ab0ea8ecd0e64',
    HERE/'probe/check.spv':'8839b0d0d2148516b845932083eb5de8a55d746f8fb54c34a49df2b50d58d39d',
}
def selector():
    original=types.ModuleType('original_driver')
    src=g.file_blob(SELECTOR,PINS[SELECTOR])
    exec(compile(src,str(SELECTOR),'exec'),original.__dict__)
    return original

def verify_provider(v):
    g.need(os.getuid()==os.geteuid()==1000 and v.BASE==PRIV and PRIV.resolve()==PRIV and
        PRIV.is_dir() and PRIV.stat().st_uid==os.getuid() and not PRIV.stat().st_mode&0o077,'Private driver folder')
    g.need(v.private_file(v.INDEX) and v.INDEX.read_bytes()==v.MANIFEST and v.private_file(v.SO)
           and v.sha(v.SO)==v.PIN and all(v.sha(p)==pin for p,pin in v.MATCH.items()),'Vulkan files changed')

def inputs():
    for path,pin in PINS.items():g.file_blob(path,pin)
    for parent,book,section in ((LAYERS,'verified.json','files'),(MESH,'build.json','outputs')):
        for leaf,pin in json.loads((parent/book).read_bytes())[section].items():g.file_blob(parent/leaf,pin)
    v=selector()
    verify_provider(v)
    return v

def render_node():
    candidates=[p for p in Path('/sys/class/drm').glob('renderD*') if (p/'device/driver').resolve().name=='aurora']
    g.need(len(candidates)==1,'Expected a single Apple render device')
    node=Path('/dev/dri')/candidates[0].name
    st=node.lstat()
    g.need(stat.S_ISCHR(st.st_mode) and os.access(node,os.R_OK|os.W_OK) and
           g.field(candidates[0]/'dev')==f'{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}','Unusable GPU')
    return node

def box(v,private,small,kind,node):
    runner=['/usr/bin/bwrap','--unshare-all','--die-with-parent','--new-session','--cap-drop','ALL',
            '--clearenv','--ro-bind','/usr','/usr','--symlink','usr/lib','/lib','--symlink','usr/bin','/bin',
            '--proc','/proc','--dev','/dev','--tmpfs','/dev/shm','--tmpfs','/tmp','--tmpfs','/run',
            '--ro-bind','/sys','/sys','--dev-bind',node,node,'--dir','/scratch','--chdir','/scratch',
            '--ro-bind',HERE/'probe','/probe','--ro-bind',MESH,'/opt/mesh',
            '--ro-bind',TOOL,'/opt/info','--ro-bind',USR,'/opt/userpages']
    variables={'PATH':'/usr/bin','LANG':'C','HOME':'/scratch','XDG_RUNTIME_DIR':'/scratch',
               'MESA_SHADER_CACHE_DISABLE':'true','VK_DRIVER_FILES':v.HOST}
    if private:
        runner+=['--ro-bind',v.INDEX,v.INDEX,'--ro-bind',v.SO,v.SO]
        variables['VK_DRIVER_FILES']=v.INDEX
    if kind!='info':
        runner+=['--ro-bind',LAYERS/'usr','/layer']
        variables.update(VK_LAYER_PATH='/layer/share/vulkan/explicit_layer.d',LD_LIBRARY_PATH='/layer/lib',
            VK_INSTANCE_LAYERS='VK_LAYER_KHRONOS_validation',VK_LOADER_DEBUG='layer')
    for key,val in variables.items():runner+=['--setenv',key,val]
    argv=['/opt/userpages','4k'] if small else []
    if kind=='info':argv+=['/opt/info','--summary']
    elif kind=='q8':argv+=['/probe/check','4096' if small else '16384']
    else:argv+=['/opt/mesh/mesh',kind,'regular','16','check']
    return list(map(str,runner+['--']+argv))

def run(args,timeout=15):
    proc=subprocess.Popen(args,env={'PATH':'/usr/bin'},start_new_session=True,stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE,stderr=subprocess.STDOUT,cwd='/tmp')
    try:
        out=proc.communicate(timeout=timeout)[0].decode(errors='replace')
    except BaseException:
        if proc.poll() is None:os.killpg(proc.pid,signal.SIGKILL)
        proc.wait(timeout=5)
        raise
    g.need(proc.returncode==0,'Probe failed '+out[-490:])
    return out

def validate(log,key,kind,expected_path):
    errors=('Validation Error','[Error','VUID-','SYNC-HAZARD','ERROR |','ERROR:',
            'GPU hang','DEVICE_LOST','dropping work','VK_ERROR_','Validation Warning','UNASSIGNED-')
    g.need(not any(x in log for x in errors),'GPU validation error '+next((line[:210] for line in log.splitlines()
        if any(x in line for x in errors)),key))
    if kind=='info':
        d=dict(re.findall(r'^\s*(deviceName|driverInfo|driverVersion|deviceType|apiVersion)\s+=\s*(.*)$',log,re.M))
        ref=json.loads((LAB/'reports/providers-plus.json').read_bytes())[key]
        g.need(len(d)==5 and all(ref[k]==v for k,v in d.items()),'GPU identity changed '+str(d))
        return d
    g.need('libVkLayer_khronos_validation.so' in log,'Validation layer absent')
    if kind=='q8':
        actual=re.findall(r'^MATCH (\d+) pages (\d+) ICD (.*)$',log,re.M)
        g.need(actual==[('16384','4096' if key.endswith('4k') and not key.endswith('16k') else '16384',str(expected_path))],
               'Compute result or loaded ICD mismatch '+str(actual))
        return 16384
    g.need('device Apple M5 Max' in log and '\ndone\n' in log,'Missing graphics result')
    g.need(re.findall(r'^pixels (\d+) (\d+) (\d+)$',log,re.M)==[('65536','28672','0')],'Pixel mismatch')
    peak=[float(v) for v in re.search(r'^peak (.*)$',log,re.M)[1].split()]
    g.need(len(peak)==8 and all(math.isfinite(x) and x>=0 for x in peak),'Invalid interpolation')
    return 65536

def probe(target):
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    g.identify(target)
    v=inputs()
    hot=g.check_cpu()
    node=render_node()
    results={}
    for small in (False,True):
        for private in (False,True):
            key=('signed' if private else 'current')+('4k' if small else '16k')
            row=results[key]={}
            for kind in ('info','q8','vs','ms','task'):
                if target==g.NEW:g.supply()
                g.observe(hot,68)
                body=run(box(v,private,small,kind,node))
                row[kind]=validate(body,key,kind,v.SO if private else DISTRIBUTION)
                g.observe(hot,72)
            print(key,row['info']['deviceName'],'Q8',row['q8'],'pixels',row['vs']+row['ms']+row['task'],flush=True)
    verify_provider(v)
    g.identify(target)
    return results

if __name__=='__main__':
    if sys.argv[1:]!=['reference']:raise SystemExit('Use reference on the default kernel.')
    probe(g.OLD)
