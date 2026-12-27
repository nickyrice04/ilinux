"""Time an unchanged input, including the actual sort, with exact full-vocabulary checks."""
import time
def validate(net,mode,emit):
    import numpy as np
    from replay import mx,require,cool,prompts
    tile=net.tile
    require(tile in (1,2,4),'no scheduled route')
    for b,t in ((1,39),(1,127),(4,127),(1,511)):
        rows=prompts(t,b,248320)
        ref=None
        for i,r in enumerate((0,tile,tile,0)):
            temp=cool(mode,6)
            net.tile=r
            net.reset()
            t0=time.perf_counter()
            y=net.forward(rows)
            mx.eval(y)
            ms=(time.perf_counter()-t0)*1e3
            scores=np.asarray(y.astype(mx.float32)).copy()
            if ref is None:ref=scores
            require(ref.shape==(b,248320) and np.isfinite(scores).all() and net.pending is None,'invalid output')
            same=np.array_equal(scores,ref)
            emit(protocol='route-schedule',shape=[b,t],order=i,setting=r,same=same,ms=round(ms,3),temp=temp)
            require(same,'logits changed')
    net.tile=tile
