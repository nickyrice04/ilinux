"""Create a reproducible 128-element addition diagnostic. No hardware or host probes."""
import argparse,hashlib,importlib.util,json,math,os,re,stat,struct,sys,tempfile
from pathlib import Path
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE))
import example
from forge import SCRATCH, LOG, SHA, ANE
PKG=BASE/'add128'
H='1a614bc1b873c51fe39fc7d3ecc2ba8f45374df4599de6b4a75c5d6c59b79de5'
Q='753e9bc0581360cc9802550528d5fa9f415fdf00aafef8d04817dabd4f0343df'
SOURCES=['20261222-021829-smoke-f739e.json','20261222-021843-smoke-46afb.json']
AUX=('generic.bin','operation.bin','procedure.bin','text-properties.bin')
FILES=('program.hwx','manifest.json','a.bin','b.bin','expected.bin','graph.onnx')
def must(x,text):
    if not x:raise ValueError(text)
def data(p,size=None):
    s=p.lstat()
    must(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.geteuid()
         and not s.st_mode&0o022 and 0<s.st_size<=1<<20 and
         (size is None or size==s.st_size),'unexpected file '+p.name)
    with p.open('rb') as f:
        raw=f.read(1+2**20)
        must(os.path.samestat(s,os.fstat(f.fileno())) and len(raw)==s.st_size,'file changed')
        return raw
def plain(p):
    must(p.resolve()==p and p.is_dir() and not p.stat().st_mode&0o022
         and p.stat().st_uid==os.getuid(),'unexpected directory')
def sdk():
    p=ANE/'qualify/ane_qualify.py'
    must(example.hashof(data(p))==Q,'qualification helper changed')
    spec=importlib.util.spec_from_file_location('qcheck',p)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
def in_files():
    a,b,c=example.values()
    return dict(zip(FILES[2:],[a,b,c,example.addition()]))
def manifest():
    spec=dict(hwx='program.hwx',hwx_sha256=H,
              cases=[dict(inputs=['a.bin','b.bin'],expected='expected.bin')],
              provenance='Eyelinux hand-generated FP16 add128, seed 0. Vane '+SHA+
                         ' via Lean 4.35.0. CPU simulator only.',
              license='MIT',shape=list(example.SHAPE),scored_lanes=128,
              checksums={k:example.hashof(v) for k,v in in_files().items()})
    return (json.dumps(spec,sort_keys=True,indent=2)+'\n').encode()
def check_values(a,b,c):
    must(len(a)==len(b)==len(c)==256,'lane bytes')
    nums=struct.unpack('<384e',a+b+c)
    for x,y,z in zip(nums,nums[128:],nums[256:]):
        must(all(math.isfinite(n) and n!=0 for n in (x,y,z)) and x+y==z,'ignored or wrong lane')
def verify(pkg=PKG):
    plain(pkg)
    must(set(p.name for p in pkg.iterdir())==set(FILES),'file set')
    must(example.hashof(data(pkg/'program.hwx',33211))==H,'pinned diagnostic changed')
    must(data(pkg/'manifest.json')==manifest(),'manifest')
    for k,v in in_files().items():must(data(pkg/k)==v,k+' differs from generator')
    check_values(*(data(pkg/n) for n in FILES[2:5]))
    q=sdk()
    res=q.validate_package(pkg)
    must(res['section_sizes']==[664,1040,56,40] and res['tasks']==1 and res['cases']==1,'loader shape')
    return res
def inspect(report):
    rec=json.loads(data(report))
    must(rec['retired'] and rec['ac'] and rec['vane']==SHA and rec['phase']=='smoke','run')
    row=rec['job']['result']
    must(row['ok'] and row['hwx']==H and row['compile-onnx']['rc']==row['validate']['rc']==0,'compiler')
    must(re.fullmatch('smoke-[a-z0-9_]{8}',row['dir']),'unexpected directory')
    p=SCRATCH/row['dir']
    plain(p)
    hwx=data(p/'program.hwx',33211)
    must(example.hashof(hwx)==H and data(p/'graph.onnx')==example.addition(),'bytes')
    m=json.loads(data(p/'manifest.json'))
    must(m==row['manifest'] and m['task_count']==1 and m['verification']=='semantic' and
         m['target']=='h17' and m['nodes'][0]['op']=='pe_add' and
         not m['has_scratch'] and not m['has_kernel'],'compiler manifest')
    must([s['direction'] for s in m['surfaces']]==['input','input','output'],'directions')
    for s in m['surfaces']:
        must(s['span']==s['section_size']==256 and s['alloc_size']==16384 and
             s['shape']==list(example.SHAPE) and s['strides']==[256,64,64],'span')
    streams=sdk().sections_module().build(hwx)[0]
    must(len(streams)==len(AUX) and list(map(bytes,streams))==[data(p/n) for n in AUX],'section mismatch')
    must([v['seed'] for v in row['cases']]==[0,5,9],'case count')
    for v in row['cases']:
        seed=v['seed']
        abc=[data(p/(name+str(seed)+'.bin'),256) for name in ('first','second','result')]
        must(abc==example.values(seed) and v['run']['rc']==0 and
             example.hashof(abc[2])==v['actual']==v['expected'],'vector')
        check_values(*abc)
    return hwx
def prepare(dest):
    must(not dest.exists(),'already present')
    raw=[inspect(LOG/r) for r in SOURCES]
    must(raw[0]==raw[1],'compiler disagreement')
    with tempfile.TemporaryDirectory(dir=dest.parent) as d:
        path=Path(d)/'pkg'
        path.mkdir(mode=0o700)
        for k,v in dict(in_files(),**{'manifest.json':manifest(),'program.hwx':raw[0]}).items():
            with (path/k).open('xb') as f:f.write(v)
            (path/k).chmod(0o400)
        verify(path)
        must(not dest.exists(),'already present')
        path.rename(dest)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--create',action='store_true')
    ap.add_argument('--check-compiler-outputs',action='store_true')
    args=ap.parse_args()
    os.umask(0o077)
    if args.create:prepare(PKG)
    if args.check_compiler_outputs:
        for r in SOURCES:inspect(LOG/r)
    print(json.dumps(dict(result=verify(),files={k:example.hashof(data(PKG/k)) for k in FILES}),indent=1))
