"""Check that the Linux changes left the tested Linux outputs intact. Ignore speed here."""
from pathlib import Path
import sys,os,json
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from score import guard,records,require,digest,checks,groups,timings
from kernels import SHA,TAPE_SHA,ORDER_SHA
def get(name):
    root=guard.RAW/name
    head,rows=records(root)
    require(head['device']=='gpu' and head['native_gather'] is False and not head['pad_decode'],'wrong backend')
    if head['variant']=='i1p2':
        require((head['extension_sha'],head['order_sha'],head['tape_sha'])==(SHA,ORDER_SHA,TAPE_SHA)
               and head['fusion']==head['wave']==head['work']==None and head['tile']==1 and
               head['threshold']==32 and head['submit_every']==1 and head['prefill_every']==2 and
               head['fused_delta'] and head['blended'],'changed native configuration')
    return rows
def quality(name):
    rows=get(name)
    out=checks(rows)
    data=next(x['rows'] for x in rows if x.get('bench')=='qwen4-quality')
    require(out['stop_count']==20 and len(rows)==21,'stops')
    return data
def timed(name):
    rows=get(name)
    timings(rows)
    result={}
    for key,items in groups(rows).items():
        hashes={r['output_sha256'] for r in items}
        require(len(hashes)==1,'unstable')
        result[key]=hashes.pop()
    return result
def compare(prefix):
    truth=quality('base1-gpu-r-quality-b4')
    out={}
    for name in ('qual1-gpu-r-quality-c1p4','exact2-gpu-r-quality-x1p4',prefix+'-gpu-r-quality-i1p2'):
        same=quality(name)
        require(same==truth,'changed QA answers or token counts for '+name)
        out[name]=len(same)
    fixed=timed('base1-gpu-r-one-b4')
    extra=timed('exact3-gpu-r-all-x2p2')
    require(len(fixed)==2 and len(extra)==6 and fixed.items()<=extra.items(),'synthetic comparison')
    require(fixed==timed('qual1-gpu-r-one-c1p4'),'scheduling changed token IDs')
    target=timed('native2-gpu-r-all-i1p2')
    require(target==extra,'native output change in trained grid')
    text=timed('qual1-gpu-r-text-c1p4')
    require(len(text)==2 and text==timed('exact3-gpu-r-text-x2p2')==timed(prefix+'-gpu-r-text-i1p2'),'text change')
    ids=sum(b*count*3 for protocol,n,b,count,c in target)
    return dict(quality=out,full_128_ID_digest=next(iter(fixed.values())),matched_shapes=len(target),
                matched_ids=ids,controlled_text_repeats=10)
if __name__=='__main__':
    os.umask(0o077)
    record=compare('native1')
    dest=here.parent/'results/replication.json'
    tmp=dest.with_suffix('.tmp')
    with tmp.open('x') as f:json.dump(record,f,indent=1)
    tmp.replace(dest)
    print(record)
