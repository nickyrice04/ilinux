"""Tiny deterministic attention checks on Vane's H17 simulator. No model or device."""
import json
import math
import re
import struct
import tempfile
from pathlib import Path

from example import call, f, hashof, model, node

N = 32
SHAPE = (1,1,N,N)
BYTES = 2*N*N
SCALE = 0.25
PIVOT = 19


def check(condition, label):
    if not condition:
        raise ValueError(label)


def pack(a):
    return struct.pack('<1024e', *(x for r in a for x in r))


def matrix(fn):
    return [[fn(i,j) for j in range(N)] for i in range(N)]


def tensor(name, shape, data):
    check(len(data) == 2*math.prod(shape), 'tensor bytes')
    return b''.join(f(1,d) for d in shape) + f(2,10) + f(8,name) + f(9,data)


def program():
    mask = pack(matrix(lambda i,j: -1000 if j>i else 0))
    axis = f(1,'axis') + f(3,3) + f(20,2)
    layers = [
        node('MatMul',['q','kt'],'score'),
        node('Mul',['score','scale'],'scaled'),
        node('Add',['scaled','causal'],'visible'),
        node('Softmax',['visible'],'prob') + f(5,axis),
        node('MatMul',['prob','v'],'y'),
    ]
    return model(layers, [(k,SHAPE) for k in ('q','kt','v')], [('y',SHAPE)], [
        tensor('scale',(1,),struct.pack('<e',SCALE)), tensor('causal',SHAPE,mask)])


def reference(q,kt,v,causal=True):
    # No compiler components or half-precision approximations in this reference.
    res=[]
    for i in range(N):
        rows=range(i+1) if causal else range(N)
        a=[SCALE*math.fsum(x*kt[d][j] for d,x in enumerate(q[i])) for j in rows]
        e=[math.exp(z-max(a)) for z in a]
        total=math.fsum(e)
        res.append([math.fsum(w*v[j][k] for j,w in enumerate(e))/total for k in range(N)])
    return res


def case(which):
    check(which in ('weights','mix','future'), 'unknown case')
    eye=matrix(lambda i,j: int(i==j))
    kt=matrix(lambda i,j: ((7*i+13*j+3*i*j)%31-15)/8)
    if which=='weights':
        return eye,kt,eye
    q=matrix(lambda i,j: ((11*i+2*j+i*j)%17-8)/16)
    v=matrix(lambda i,j: ((13*i+7*j+i*j)%29-14)/16)
    if which=='future':
        for i in range(N):
            kt[i][PIVOT]=3 if i%2 else -3
            v[PIVOT][i]=1 if i%2 else -1
    return q,kt,v


def stats(raw, expected):
    check(len(raw)==BYTES, 'output size')
    got=struct.unpack('<1024e',raw)
    check(all(math.isfinite(x) for x in got),'non-finite values')
    diff=[abs(got[i*N+j]-expected[i][j]) for i in range(N) for j in range(N)]
    return dict(count=len(diff),mean=sum(diff)/len(diff),peak=max(diff))


def assess(which, raw):
    q,kt,v=case(which)
    d=stats(raw, reference(q,kt,v))
    check(d['peak']<=1/256 and d['mean']<=.0005,'outside numerical tolerance')
    d['unmasked_peak']=stats(raw,reference(q,kt,v,False))['peak']
    check(d['unmasked_peak']>.1, 'negative control failed')
    if which=='weights':
        vals=struct.unpack('<1024e',raw)
        d['future_nonzero']=sum(vals[i*N+j]!=0 for i in range(N) for j in range(i+1,N))
        d['worst_row_mass_error']=max(abs(math.fsum(vals[i*N:(i+1)*N])-1) for i in range(N))
        check(d['future_nonzero']==0 and min(vals)>=0 and d['worst_row_mass_error']<=1/256,
              'causal leak or bad row sum')
    return dict(d,sha256=hashof(raw))


def read(root,name):
    p=root/name
    check(p.is_relative_to(root) and p.resolve()==p and p.is_file() and 0<p.stat().st_size<2<<20,'size or path')
    return p.read_bytes()


def get(src, inputs, outputs, constants, span):
    kind=src.get('from','stage')
    def ok(n):
        check(type(n) is int and 0<=n<2<<20,'offset or index')
        return n
    if kind=='input':
        out=inputs[ok(src['index'])]
    elif kind=='const':
        i=ok(src['offset'])
        out=constants[i:i+ok(src['bytes'])]
    elif kind=='stage':
        out=outputs[src['stage'],ok(src.get('output',0))]
    elif kind=='packed':
        new=bytearray(span)
        used=bytearray(span)
        for part in src['slots']:
            check(part['from']!='packed','recursive slot')
            where=ok(part['dst_offset'])
            n=ok(part['bytes'])
            check(n>0 and where+n<=span and not any(used[where:where+n]),'slot bounds')
            new[where:where+n]=get(part,inputs,outputs,constants,n)
            used[where:where+n]=bytes([1])*n
        out=bytes(new)
    else:
        raise ValueError('unknown source')
    check(len(out)==span,'span discrepancy')
    return out


def simulate(base,chain,progs,cmd,which):
    data=list(map(pack,case(which)))
    outs={}
    constants=read(base,chain['constants']) if chain.get('constants') else b''
    for i,(s,m) in enumerate(progs):
        shapes=[a['span'] for a in m['surfaces'] if a['direction']=='input']
        check(len(shapes)==len(s['inputs']) and all(0<v<=1<<20 for v in shapes),'surfaces')
        args=['--hwx',base/s['hwx']]
        for j,(src,sz) in enumerate(zip(s['inputs'],shapes)):
            b=get(src,data,outs,constants,sz)
            path=base/f'{which}_{i}_{j}.in'
            path.write_bytes(b)
            args+=['--input',path]
        name=f'{which}_{i}.out'
        cmd('sim-hwx',*args,'--out',base/name)
        result=read(base,name)
        name=s['name']
        slices=m.get('outputs') or [dict(offset=0,bytes=len(result))]
        for j,info in enumerate(slices):
            start,n=info['offset'],info['bytes']
            check(0<=start<start+n<=len(result) and (name,j) not in outs,'stage output')
            outs[name,j]=result[start:start+n]
    output,=chain['outputs']
    return get(output,data,outs,constants,BYTES)


def exercise(lean,run):
    base=Path(tempfile.mkdtemp(dir='/work',prefix='attention-'))
    src=base/'attention.onnx'
    src.write_bytes(program())
    meta={'dir':base.name,'onnx':hashof(program()),'calls':[],'programs':[],'cases':{}}
    def cmd(mode,*args):
        r=call(lean,run,mode,*args)
        meta['calls'].append(dict(op=mode,rc=r['rc'],ms=r['ms']))
        if r['rc']!=0:
            meta['failure']=r['log'][:700]
            raise ValueError(mode)
    try:
        cmd('compile-onnx','--target','h17','--model',src,'--out-dir',base,'--emit-sections')
        chain=json.loads(read(base,'chain.json'))
        check(chain['verification']=='semantic' and chain['version']==2 and chain['kind']=='dag','graph')
        check(chain['inputs']==[dict(name=a,bytes=BYTES) for a in ['q','kt','v']],'input order')
        meta['flags']=[chain['requires_non_nan_inputs'],chain['requires_ne_norm_inputs']]
        check(0<len(chain['stages'])<=12,'stage count')
        progs=[]
        for s in chain['stages']:
            raw=read(base,s['hwx'])
            cmd('validate','--hwx',base/s['hwx'],'--check-tasks')
            m=json.loads(read(base,s.get('manifest','manifest.json')))
            check(m['verification']=='semantic' and m['target']=='h17','target')
            progs.append((s,m))
            meta['programs'].append(dict(name=s['name'],sha256=hashof(raw),size=len(raw),
                                        tasks=m['task_count'],ops=[x['op'] for x in m['nodes']]))
        values={}
        for which in ('weights','mix','future'):
            raw=simulate(base,chain,progs,cmd,which)
            (base/f'{which}.result').write_bytes(raw)
            meta['cases'][which]=assess(which,raw)
            values[which]=raw
        cut=PIVOT*N*2
        check(values['mix'][:cut]==values['future'][:cut] and
              values['mix'][cut:]!=values['future'][cut:], 'changed prefix or identical suffix')
        meta['stable_prefix']=PIVOT
        return True,meta
    except (ValueError,KeyError,TypeError,IndexError,OSError) as e:
        meta['problem']=str(e)[:160]
        return False,meta
