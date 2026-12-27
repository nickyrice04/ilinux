"""Compile and validate only fixed GLSL programs. Embed them in the native module."""
import os,sys,hashlib,subprocess as sp,struct
from pathlib import Path
here=Path(__file__).resolve().parent
out=Path.home()/'eyelinux/build/night/q8'
os.umask(0o077)
def emit():
    lines=[]
    for k in (512,2048):
        for path,rows in ((0,8),(1,2),(2,2),(2,4),(3,32),(4,32),(5,32)):
            sym=f'shader_{k}_{path}_{rows}'
            dst=out/(sym+'.spv')
            sp.run(['glslangValidator','-V','--target-env','vulkan1.2','-S','comp',
                    '-DK='+str(k)+'u','-DPATH='+str(path),'-DR='+str(rows)+'u',
                    '-o',dst,here/'experts.comp'],check=True,timeout=10)
            sp.run(['spirv-val','--target-env','vulkan1.2',dst],check=True,timeout=6)
            data=dst.read_bytes()
            values=','.join(hex(v[0]) for v in struct.iter_unpack('<I',data))
            key='eyelinux_gather_q8_'+hashlib.sha256(data).hexdigest()
            lines.append(f'if (K=={k} && kind=={path} && rows=={rows}) {{ static constexpr uint32_t {sym}[]={{'+values+
                       '}; return {"'+key+'",'+sym+'}; }')
    tmp=out/'bytecode.h.tmp'
    tmp.write_text('\n'.join(lines)+'\n')
    tmp.replace(out/'bytecode.h')
if __name__=='__main__':emit()
