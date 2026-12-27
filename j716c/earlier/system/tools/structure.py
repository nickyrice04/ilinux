"""Small local-only checks for exported performance paths.

Summaries contain identities, counts and cross-checks. No disassembly or
pseudocode leaves the process. All comparison targets remain inert.
"""
from pathlib import Path
import json,sys,struct
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[1]/'efficiency/metal')]
import local as api
from local import require
from policy import body,direct_count
from ordered import run,analyze
from scheduling import Reader

def unique(rows,stem):
    options=[g for g in rows if g['name_source']=='export' and g.get('name') and
             stem in g['name'] and 0<g['size']<=4096]
    require(len(options)==1,'ambiguous, missing or outsize export')
    return options[0]
def branch_calls(tex,pc,goal,stem,name,pseudo,edges):
    n=direct_count(tex,pc,goal)
    direct=sum(not c['indirect'] and c['name']==name for c in edges)
    require(n==direct and (not direct or stem in pseudo),'call mismatch')
    return n
def readrows(raw,entry,size,decoder):
    code=body(raw,entry,size)
    require(len(code)%4==0,'alignment')
    out=[]
    for i,(v,) in enumerate(struct.iter_unpack('<I',code)):
        row=decoder.one(entry+4*i,v) or ''
        op=row.partition(' ')[0]
        if not op:
            if v&0xfffff800==0xd71f0800 or v&0xfffff81f==0xd61f081f:op='tail'
            elif v in (0xd65f0bff,0xd65f0fff):op='return'
            elif v&0xfffff800==0xd73f0800 or v&0xfffff81f==0xd63f081f:op='indirect'
            else:op='other'
        out.append((op,row,v))
    return out

def relate(tag,terms,wanted,inspect=None):
    path,meta=api.verify(tag)
    catalog=json.loads((HERE.parents[1]/'mac-reference/coverage.json').read_bytes())
    matches=[k for k in ('25G83','26B123') if meta['image_uuid'] in catalog[k]['components'].values()]
    require(matches==['25G83'],'image build')
    fn,=run(tag,('native_functions_list',{'limit':5000}))
    require(fn['total']==len(fn['functions']),'incomplete')
    rows={k:unique(fn['functions'],term) for k,term in terms.items()}
    ids={k:int(row['address'],0) for k,row in rows.items()}
    require(len(set(ids.values()))==len(terms),'alias')
    need={label:row['name'] for label,row in rows.items()}
    facts={}
    for i in range(0,len(need),6):
        facts.update(analyze(tag,dict(list(need.items())[i:i+6])))
    raw=path.read_bytes()
    require(api.hashlib.sha256(raw).hexdigest()==meta['sha256'],'changed image')
    out=dict(image=tag,uuid=meta['image_uuid'],sha256=meta['sha256'],matches=matches,
             tool='Craft Anything 0.7.0',sites={},direct={})
    for key,(pseudo,edges,lim) in facts.items():
        out['sites'][key]=dict(calls=len(edges),indirect=sum(c['indirect'] for c in edges),
            unnamed=sum(not c['name'] for c in edges),limitations=lim)
    for key,to,count in wanted:
        pseudo,edges,lim=facts[key]
        n=branch_calls(body(raw,ids[key],rows[key]['size']),ids[key],ids[to],terms[to],need[to],pseudo,edges)
        require(n==count,'unexpected number of calls')
        out['direct'][key+' to '+to]=n
    if inspect:
        d=Reader()
        try:
            def read(key):return readrows(raw,ids[key],rows[key]['size'],d)
            def check_call(src,dst,idx):
                lines=read(src)
                require(0<=idx<len(lines),'call index')
                require(direct_count(struct.pack('<I',lines[idx][2]),ids[src]+4*idx,
                                     ids[dst])==1,'different target')
            out['evidence']=inspect(read,need,facts,check_call)
        finally:d.close()
    return out
