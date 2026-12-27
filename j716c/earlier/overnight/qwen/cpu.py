"""Promote projections in the portable CPU implementation before reduction."""
import mlx.core as mx
import types

def cpu_project(self,path,x,experts=None):
    w=self.w[path+'.weight']
    if path not in self.quant_groups:
        if experts is not None:raise ValueError('expected compressed expert')
        y=x.astype(mx.float32)@w.astype(mx.float32).T
    else:
        scales,biases=self.w[path+'.scales'],self.w[path+'.biases']
        group=self.quant_groups[path]
        args=(x.astype(mx.float32),w,scales,biases)
        if experts is None:y=mx.quantized_matmul(*args,group_size=group,bits=8)
        else:y=mx.gather_qmm(*args,rhs_indices=experts,group_size=group,bits=8)
    return y.astype(x.dtype)

def prepare(model):
    if mx.default_device()!=mx.cpu:raise ValueError('CPU candidate only')
    for path in model.quant_groups:
        if path.endswith('embed_tokens'):continue
        for s in ('.scales','.biases'):
            k=path+s
            model.w[k]=model.w[k].astype(mx.float32)
            mx.eval(model.w[k])
    model.project=types.MethodType(cpu_project,model)
