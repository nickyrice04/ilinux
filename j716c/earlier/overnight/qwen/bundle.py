"""Decode-only, one lane. Stack compatible affine projections without requantizing."""
import mlx.core as mx
import mlx.nn as nn
from network import per_stream
from verified import require

def stack(net,p,keys,rows,k,repeat=1):
    group,={net.quant_groups[p+a] for a in keys}
    stem=p+'compact'
    require(group in (64,128) and stem not in net.quant_groups and len(keys)==len(rows),'group')
    values={}
    for field in ('.weight','.scales','.biases'):
        data=[net.w[p+a+field] for a in keys]
        packed=field=='.weight'
        cols=k//4 if packed else k//group
        require(all(v.shape==(n,cols) and v.dtype==(mx.uint32 if packed else mx.bfloat16)
                    for n,v in zip(rows,data)),'incompatible row order or representation')
        values[stem+field]=mx.concatenate(data+[data[-1]]*(repeat-1),axis=0)
    mx.eval(values)
    net.w.update(values)
    net.quant_groups[stem]=group

def prepare(net):
    need_same=set()
    for i,kind in enumerate(net.types):
        p=f'language_model.model.layers.{i}.'
        for name in ('attn_','mlp_'):
            stack(net,p+name+'hyper_connection.',('input_mix_weight_down','block_inject_weight'),
                  (256,4),8192,repeat=2)
        if kind=='linear_attention':
            a=p+'linear_attn.'
            fields=('in_proj_z','in_proj_a','in_proj_b')
            if net.quant_groups[a+'in_proj_qkv']==net.quant_groups[a+'in_proj_z']:
                stack(net,a,('in_proj_qkv',)+fields,(8192,4096,32,32),2048)
                need_same.add(a)
            else:
                stack(net,a,fields,(4096,32,32),2048)
        else:
            require(kind=='full_attention','attention type')
            stack(net,p+'self_attn.',('q_proj','k_proj','v_proj'),(8192,512,512),2048)
    require(len(need_same)==9,'checkpoint groups changed')
    net.same_group=need_same

def streams(net,p,x):
    norm=per_stream(x,net.w[p+'hc_norm.weight'])
    q=net.project(p+'compact',norm)
    hidden=nn.silu(q[...,:256]*.25)
    mixed=norm*mx.sigmoid(net.project(p+'input_mix_weight_up',hidden))
    y=mixed.reshape(1,1,4,2048).mean(axis=-2)
    return y,2*mx.sigmoid(.25*q[...,256:260])

def recurrent(net,p,x):
    conv,state=net.cache[p]
    h=net.project(p+'compact',x)
    if p in net.same_group:
        qkv,z,a,b=mx.split(h,[8192,12288,12320],axis=-1)
    else:
        qkv=net.project(p+'in_proj_qkv',x)
        z,a,b=mx.split(h,[4096,4128],axis=-1)
    y,state,conv=mx.fast.gdn_conv_delta_update(
        conv,qkv,net.w[p+'conv1d.weight'],a,b,net.w[p+'A_log'],net.w[p+'dt_bias'],state,
        2048,1/128,128**-.5,1e-6/128)
    net.cache[p]=conv,state
    y=mx.fast.rms_norm(y,net.w[p+'norm.weight'],1e-6).flatten(-2)
    return net.project(p+'out_proj',(y*mx.sigmoid(z.astype(mx.float32))).astype(x.dtype))

def attention(net,p,x,start):
    q,k,v=mx.split(net.project(p+'compact',x),[8192,8704],axis=-1)
    q,gate=mx.split(q.reshape(1,1,16,512),2,axis=-1)
    def rotate(t,name):
        t=mx.fast.rms_norm(t,net.w[p+name+'_norm.weight'],1e-6)
        return mx.fast.rope(t.swapaxes(1,2),64,traditional=False,base=1e7,scale=1.,offset=start)
    q,k=rotate(q,'q'),rotate(k.reshape(1,1,2,256),'k')
    v=v.reshape(1,1,2,256).swapaxes(1,2)
    old_k,old_v=net.cache[p]
    k,v=mx.concatenate([old_k,k],axis=2),mx.concatenate([old_v,v],axis=2)
    net.cache[p]=k,v
    y=mx.fast.scaled_dot_product_attention(q,k,v,scale=1/16,mask=None)
    return net.project(p+'o_proj',(y.swapaxes(1,2)*mx.sigmoid(gate)).flatten(-2))

def blended(net,p,x):
    """Use the existing GPU reduction only for the native BF16 x FP32 case."""
    scores=net.project(p+'gate',x.astype(mx.float32))
    pick=mx.argpartition(-scores,kth=7,axis=-1)[...,:8]
    coeffs=mx.softmax(mx.take_along_axis(scores,pick,axis=-1),axis=-1)
    def mlp(stem,a,ids=None):
        z=net.project(stem+'up_proj',a,ids)*nn.silu(net.project(stem+'gate_proj',a,ids))
        return net.project(stem+'down_proj',z,ids)
    shared=mlp(p+'shared_expert.',x)*mx.sigmoid(net.project(p+'shared_expert_gate',x))
    routed=mlp(p+'switch_mlp.',x[...,None,None,:],pick).squeeze(-2)
    require(x.dtype==routed.dtype==mx.bfloat16 and coeffs.dtype==mx.float32 and
            routed.shape==(1,1,8,2048) and coeffs.shape==(1,1,8),'unexpected routed values')
    return shared+mx.fast.inkling_moe_combine(routed,coeffs)
