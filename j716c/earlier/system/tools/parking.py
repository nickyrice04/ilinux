"""Recover the idle and performance update relationship in two pinned local images.

Use only hashed symbol selectors and summaries. No raw tool output leaves this
process. This checks direct edges and structural alternatives, not their use.
"""
from pathlib import Path
from hashlib import sha256
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from structure import relate,run,require,direct_count
from flush import controls,reaches

SITES={
    'enter':('d006dbad83fa92c5','cpu idle enter'),
    'exit':('433e65397628e814','cpu idle exit'),
    'timer update':('5d0ae0600989e43b','cpu idle update'),
    'idle core':('a5f53f0f2669c59c','cpu idle core'),
    'timer core':('f5729d488d312691','cpu idle timer core'),
    'performance update':('abae87980af3abd4','perf state cpu update')}
SOC={'enter':('8e33d6ffa33237a2','cpu idle enter'),
     'exit':('a0605bd703b90701','cpu idle exit')}
LINKS=[('enter','idle core',1),('exit','idle core',1),
       ('timer update','timer core',1),('idle core','performance update',1),
       ('timer core','performance update',1)]

def select(names,sites):
    out={}
    for key,(pin,terms) in sites.items():
        choices=[n for n in names if sha256(n.encode()).hexdigest()[:16]==pin]
        require(len(choices)==1 and all(t in choices[0].lower() for t in terms.split()),
                'identity or classification mismatch')
        out[key]=choices[0]
    return out

def paths(lines,site):
    graph=controls(lines)
    require(reaches(graph,0,site),'unreachable call')
    ret=[i for i,(op,_,_) in enumerate(lines) if op in ('ret','retab','retaa','return')]
    require(ret and any(reaches(graph,site,t) for t in ret),'no normal path')
    return any(reaches(graph,0,t,[site]) for t in ret)

def describe(tag,sites,edges):
    raw,=run(tag,('native_functions_list',{'limit':5000}))
    require(raw['total']==len(raw['functions']),'short index')
    exports=[row for row in raw['functions'] if row.get('name') and row['name_source']=='export']
    names=select([item['name'] for item in exports],sites)
    pc={k:next(int(r['address'],0) for r in exports if r['name']==n) for k,n in names.items()}
    def inspect(read,need,facts,check):
        alt={}
        for a,b,_ in edges:
            if a=='timer core':continue   # no decoded ordinary return
            seq=read(a)
            loc,=[i for i,(_,_,bits) in enumerate(seq)
                  if direct_count(bits.to_bytes(4,'little'),pc[a]+4*i,pc[b])]
            check(a,b,loc)
            alt[a+' to '+b]=paths(seq,loc)
        require(all(v==(k=='idle core to performance update') for k,v in alt.items()),
                'unexpected control flow')
        return dict(possible_return_without_direct_call=alt,
                    dispatch_between_images_established=False,hardware_settings_known=False)
    return relate(tag,names,edges,inspect)

def main():
    return dict(common=describe('ApplePMGR',SITES,LINKS),
                soc=describe('AppleT6050PMGR',SOC,[]))
if __name__=='__main__':print(json.dumps(main(),indent=2,sort_keys=True))
