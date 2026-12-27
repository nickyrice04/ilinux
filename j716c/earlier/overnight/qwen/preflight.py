"""Local candidate routing for grouped affine expert matmuls. Never alters a model file."""
import mlx.core as mx
import mlx.nn as nn

def ordered_experts(self,p,x):
    # Match the upstream switch-layer ordering. Undo every permutation before
    # combining experts with the router weights in the original top-k order.
    scores=self.project(p+'gate',x.astype(mx.float32))
    ids=mx.argpartition(-scores,kth=7,axis=-1)[...,:8]
    weights=mx.softmax(mx.take_along_axis(scores,ids,axis=-1),axis=-1)
    shared=p+'shared_expert.'
    value=self.project(shared+'up_proj',x)
    value*=nn.silu(self.project(shared+'gate_proj',x))
    shared=self.project(shared+'down_proj',value)*mx.sigmoid(self.project(p+'shared_expert_gate',x))
    indices=ids.flatten()
    order=mx.argsort(indices)
    inv=mx.argsort(order)
    exp=indices[order]
    rows=x.reshape(-1,1,x.shape[-1])[order//8]
    def packed(name,inputs):
        path=p+'switch_mlp.'+name
        return mx.gather_qmm(inputs,self.w[path+'.weight'],self.w[path+'.scales'],
                             self.w[path+'.biases'],rhs_indices=exp,sorted_indices=True,
                             group_size=self.quant_groups[path],bits=8)
    value=packed('up_proj',rows)
    value*=nn.silu(packed('gate_proj',rows))
    # Each row in the down projection has its own independent input.
    result=packed('down_proj',value)[inv].reshape(*ids.shape,x.shape[-1])
    return shared+(result*weights[...,None]).sum(-2).astype(x.dtype)
