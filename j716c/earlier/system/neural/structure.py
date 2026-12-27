"""Reproduce the narrow structural claims on the archived Mac executables.
Only the derived counts, image IDs and labels needed for reasoning leave the process.
"""
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import local,policy
def summarize(tag,keys,edges):
    path,meta=local.verify(tag)
    idx,=local.run(tag,('native_functions_list',dict(limit=5000)))
    local.require(len(idx['functions'])==idx['total'],'symbol scan')
    pick={}
    for k,term in keys.items():
        f,=[v for v in idx['functions'] if term==v.get('name') or
            tag.startswith('Apple') and v.get('name','').startswith(term)]
        local.require(f['name_source']!='synthetic','missing symbol')
        pick[k]=f
    data=policy.analyze(tag,{k:v['name'] for k,v in pick.items()})
    results={}
    for k,(code,calls,limitations) in data.items():
        chosen={}
        for key,stem in edges.get(k,{}).items():
            found=[v for v in calls if not v['indirect'] and (v['name'] or '').startswith(stem)]
            local.require(len(found)==1,'expected direct call')
            selected=dict(count=len(found),recovered_text_agrees=stem.strip('_') in code)
            if tag.startswith('Apple'):
                caller=pick[k]
                address=int(caller['address'],0)
                target,=[v for v in idx['functions'] if v['name']==found[0]['name']]
                raw=policy.body(path.read_bytes(),address,caller['size'])
                hits=policy.direct_count(raw,address,int(target['address'],0))
                local.require(hits==1,'independent call check')
                selected['direct_crosscheck']=hits
            chosen[key]=selected
        results[k]=dict(calls=len(calls),indirect=sum(bool(v['indirect']) for v in calls),
                        unnamed=sum(not v['name'] for v in calls),limitations=limitations,connections=chosen)
    return dict(uuid=meta['image_uuid'],sha256=meta['sha256'],methods=results)
def driver(k):return '__ZN9ANEDriver'+str(len(k))+k+'E'
def run():
    daemon=dict(lookup='+[_ANEProgramCache programForConnection:model:bundleID:]',
                key='+[_ANEProgramCacheKey programCacheKeyWithModel:bundleID:]',
                clear='+[_ANEProgramCache removeAllProgramsForConnection:]',
                ref='-[_ANEProgramForLoad addCachedReference]',
                drop='-[_ANEProgramForLoad removeCachedReference]')
    edges={m:dict(sync='_dispatch_sync') for m in ('lookup','ref','drop')}
    drv={k:driver(v) for k,v in dict(selector='findBestANE_gated',create='ANE_ProgramCreate_gated',
                                     instance='ANE_ProgramCreateInstance_gated',request='ANE_ProgramSendRequest',
                                     prepare='ANE_ProgramPrepare_gated').items()}
    deps=dict(selector=dict(select='__Z17SelectBestANECore',stats='__Z14UpdateANEStats'),
              create=dict(handle=driver('ANE_CreateProgramHandle_gated'),mapping=driver('findProgramANEMapping_gated')),
              instance=dict(handle=driver('ANE_CreateProgramHandle_gated')))
    return dict(aned=summarize('aned',daemon,edges),driver=summarize('AppleH16ANEInterface',drv,deps))
if __name__=='__main__':print(json.dumps(run(),indent=1))
