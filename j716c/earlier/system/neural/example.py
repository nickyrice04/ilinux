"""An original, self-contained, exactly representable add128 graph. No weight downloads."""
from pathlib import Path
import hashlib,json,math,struct,tempfile
def u(n):
    if type(n)!=int or not 0<=n<1<<63:raise ValueError('integer field')
    return bytes([n]) if n<128 else bytes([128|n&127])+u(n>>7)
def f(n,x):
    if type(x)==int:return u(8*n)+u(x)
    if isinstance(x,str):x=x.encode()
    return u(8*n+2)+u(len(x))+x
def desc(name,shape):
    dims=b''.join(f(1,f(1,n)) for n in shape)
    return f(1,name)+f(2,f(1,f(1,10)+f(2,dims)))
def node(op,inputs,name):
    return b''.join(f(1,x) for x in inputs)+f(2,name)+f(3,'op_'+name)+f(4,op)
def model(nodes,ports,outputs,constants=()):
    graph=b''.join(f(1,x) for x in nodes)+f(2,'eye_check')
    graph+=b''.join(f(5,x) for x in constants)
    graph+=b''.join(f(t,desc(name,s)) for t,items in ((11,ports),(12,outputs)) for name,s in items)
    return f(1,9)+f(7,graph)+f(8,f(2,23))
SHAPE=(1,4,1,32)  # four 64-byte rows, no ignored padding
def addition():
    return model([node('Add',['a','b'],'y')],[('a',SHAPE),('b',SHAPE)],[('y',SHAPE)])
def values(seed=0):
    # All exact in FP16. Nonzero even first operand in sixteenths and odd second.
    a=[(1 if k%2==0 else -1)*2*(k+1) for k in range(128)]
    b=[2*((k*37+seed*3)%23)-21 for k in range(128)]
    c=[x+y for x,y in zip(a,b)]
    return [struct.pack('<128e',*(x/16 for x in items)) for items in (a,b,c)]
def hashof(data):return hashlib.sha256(data).hexdigest()
def call(lean,run,cmd,*args):
    root=Path('Run.lean')
    if not root.exists():root.write_text('import Main\n')
    return run([lean,'-j2','--run','Run.lean',cmd,*[str(a) for a in args]],timeout=12)
def exercise(lean,run):
    base=Path(tempfile.mkdtemp(dir='.',prefix='smoke-'))
    p=base/'program.hwx'
    start=base/'graph.onnx'
    start.write_bytes(addition())
    root=dict(dir=base.name,onnx=hashof(start.read_bytes()))
    for mode,args in (('compile-onnx',['--target','h17','--model',start,'--out-dir',base,'--emit-sections']),
                      ('validate',['--hwx',p,'--check-tasks'])):
        r=call(lean,run,mode,*args)
        root[mode]=r
        if r['rc']:return False,root
    root['hwx']=hashof(p.read_bytes())
    root['manifest']=json.loads((base/'manifest.json').read_bytes())
    root['cases']=[]
    for seed in (0,5,9):
        a,b,c=values(seed)
        left,right,out=[base/(x+str(seed)+'.bin') for x in ('first','second','result')]
        left.write_bytes(a)
        right.write_bytes(b)
        r=call(lean,run,'sim-hwx','--hwx',p,'--input',left,'--input',right,'--out',out)
        raw=out.read_bytes() if not r['rc'] and out.is_file() else b''
        root['cases'].append(dict(seed=seed,run=r,expected=hashof(c),actual=hashof(raw),size=len(raw)))
        if raw!=c:return False,root
    return True,root
