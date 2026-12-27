"""Private model layout helpers. The on-disk checkpoint always stays unchanged."""
import mlx.core as mx
from verified import require
def pack(a,words):
    if not words:return a
    e,n,k=a.shape
    require(e==256 and n in (512,2048) and k%words==0 and 0<words<=16,'packing dimensions')
    # Each group of 32 output rows gets consecutive lane reads within a tile.
    x=a.reshape(e,n//32,32,k//words,words).transpose(0,1,3,2,4)
    return mx.contiguous(x).reshape(e,n,k)
def unpack(a,words):
    if not words:return a
    e,n,k=a.shape
    return mx.contiguous(a.reshape(e,n//32,k//words,32,words).transpose(0,1,3,2,4)).reshape(e,n,k)
def layout(weights,w,m):
    table,scale,bias=weights
    return pack(table,w),pack(scale,m),pack(bias,m)
def apply(net,path,x,ids):
    import schedule
    require(net.quant_groups[path]==64 and path.endswith(('.up_proj','.gate_proj','.down_proj')),
            'routed geometry changed')
    b,n,k=ids.shape
    require(1<=b<=4 and k==8 and 1<=n<=2048,'unexpected routes')
    if b*n>=32:
        if net.pending is None or net.pending[0] is not ids:net.pending=(ids,schedule.prepare(ids))
        views=net.pending[1]
        if path.endswith('.down_proj'):net.pending=None
        sorted_=True
    else:
        routes=mx.contiguous(ids.reshape(1,b*n,8))
        views=[(routes,routes)]
        sorted_=False
    w=net.w[path+'.weight']
    s=net.w[path+'.scales']
    bias=net.w[path+'.biases']
    cfg=net.layout[x.shape[-1]]
    f=mx.contiguous(x.reshape(1,b*n,*x.shape[2:]))
    ys=[net.packed(f[:,i*512:i*512+idx.shape[1]],w,s,bias,idx,order,*cfg,sorted_)
        for i,(idx,order) in enumerate(views)]
    y=ys[0] if len(ys)==1 else mx.concatenate(ys,axis=1)
    return y.reshape(b,n,k,1,w.shape[1])
