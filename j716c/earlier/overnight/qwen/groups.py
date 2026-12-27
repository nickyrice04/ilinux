"""The existing generated inventory and cancellation control on the audited text model."""
from pathlib import Path
import sys,time
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from replay import check,create,emit,require,cool,resources,MODEL,ROOT,mx,digest,read_mac,question
sys.path.insert(0,str(ROOT/'benchmarks/match'))
import branches as b
from branch import fixture,prepare,Prefix
from run import decode,STOP_IDS

def run(net,codec,kind):
    doc,qs,answers=fixture()
    require(digest([doc,qs,answers])==b.FIXTURE,'unexpected test case')
    rows,common=prepare(codec,doc,qs,net.budget,12)
    require(len(common)==1050 and [len(r) for r in rows]==[1079]*4,'shape drift')
    # Directly call the unmodified public tester, including expectations for
    # every output token and the exact first occurrence of a stop ID.
    if kind=='compare':
        widths=[1,4,4,1,4,1,1,4]
    elif kind=='inventory':
        widths=[1,4]
    elif kind=='first':
        widths=[1,'first','first',1,'first',1,1,'first']
    elif kind=='cancel':
        cool('gpu',6)
        saved=Prefix.capture(net,common)
        for k in range(6):
            suffix=b.fork(net,saved,rows,mx)
            for _ in range(k):
                scores=net.forward(suffix)
                picks=mx.argmax(scores,axis=-1)
                ok=mx.all(mx.isfinite(scores))
                mx.eval(picks,ok)
                require(ok.item(),'non-finite cancelled output')
                suffix=[[i] for i in picks.tolist()]
                require(len(suffix)==4 and all(x[0] not in STOP_IDS for x in suffix),'invalid partial group')
            # Cancel without returning the tentative completion. Keep only the
            # original request-owned snapshot, then evaluate another request.
            net.reset()
            pos=k%len(rows)
            out,data=decode(net,[rows[pos]],12,stop=True,codec=codec,split_at=len(common),saved=saved,
                            target=answers[pos])
            require(data['output_sha256']==b.EXPECTED[pos],'post-cancellation mismatch')
            emit(cancel=k,restored=True,tokens=len(out[0]),stop=data['stopped'])
            if k!=5:cool('gpu',4)
        return
    else:raise ValueError('unsupported trial')
    for i,width in enumerate(widths):
        pair=i//2
        order=[(k+pair)%4 for k in range(4)]
        start=cool('gpu',8)
        emit(attempt=i,width=width,start_C=start)
        b.run_group(net,mx,codec,rows,common,answers,width,order,pair)
        emit(completed=i,end_C=resources('gpu'))
def main(mode,folder,kind,variant):
    check()
    require(mode=='gpu' and Path(folder)==MODEL,'only the audited GPU path')
    net,codec=create(mode,variant,kind)
    try:
        run(net,codec,kind)
        emit(done=True)
    finally:
        net.reset()
        net.lex.close()
if __name__=='__main__':main(*sys.argv[1:])
