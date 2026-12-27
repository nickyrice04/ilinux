"""Extend the frozen geometry and dispatch adapter by one checked scheduling buffer."""
from pathlib import Path
import os,sys,hashlib,struct,subprocess as sp
here=Path(__file__).resolve().parent
out=Path.home()/'eyelinux/build/night/order'
def derive():
    raw=(here.parent/'q8/q8.cpp').read_bytes()
    if hashlib.sha256(raw).hexdigest()!='37391985e4bf4d2c3d0dc1a88a51ccfbc187c02d388741618a89236c7a53984f':
        raise ValueError('source revision drift')
    src=raw.decode()
    for a,b in [
        ('EyeQ8','EyePrefill'),('eye_q8','eye_order'),('v.size()==5','v.size()==6'),
        ('expected five','expected six'),
        ('const int count=ids.shape(1)', 'check(v[5].dtype()==mx::uint32 && v[5].shape()==ids.shape(),"bad permutation");\n    const int count=ids.shape(1)'),
        ('first seven','first nine'),('experts.comp','routes.comp'),
        ('static_assert(offsetof(vk::ComputeParams,lhs_offset)==24);',
         'params.rhs_offset=base(v[5]);params.output_offset=v[4].size();\n        static_assert(offsetof(vk::ComputeParams,output_offset)==32);'),
        ('ComputeBinding,6','ComputeBinding,7'), ('bind[5]','bind[6]'),
        ('const array& ids,int which','const array& ids,const array& order,int which'),
        ('in{x,w,s,b,ids}','in{x,w,s,b,ids,order}')]:
        if a not in src:raise ValueError('adapter mismatch')
        src=src.replace(a,b)
    (out/'order.cpp').write_text(src)
def emit():
    lines=[]
    for k in (512,2048):
        for tile in (1,2,4):
            sym=f'ordered_{k}_{tile}'
            dst=out/(sym+'.spv')
            sp.run(['glslangValidator','-V','--target-env','vulkan1.2','-S','comp',
                    '-DK='+str(k)+'u','-DT='+str(tile)+'u',
                    '-o',dst,here/'routes.comp'],check=True,timeout=10)
            sp.run(['spirv-val','--target-env','vulkan1.2',dst],check=True,timeout=6)
            data=dst.read_bytes()
            values=','.join(hex(v[0]) for v in struct.iter_unpack('<I',data))
            key='eyelinux_routing_'+hashlib.sha256(data).hexdigest()
            lines.append(f'if (K=={k} && kind=={tile} && rows==32) {{ static constexpr uint32_t {sym}[]={{'+values+
                        '}; return {"'+key+'",'+sym+'}; }')
    (out/'bytecode.h').write_text('\n'.join(lines)+'\n')
if __name__=='__main__':
    os.umask(0o077)
    derive()
    emit()
