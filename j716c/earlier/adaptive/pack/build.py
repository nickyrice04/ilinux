"""Compile and validate only the enumerated layouts on the installed MLX build."""
from pathlib import Path
import hashlib,json,os,struct,subprocess as sp,sys,tempfile
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D.parents[1]/'qwen'),str(D.parent)]
from dense.build import OBJ,VK,NB,FLAGS,digest
import kernels as k
from verified import require
# pack counts uint32 words per lane, meta selects interleaved coefficients.
GEOM=[(0,0,u)for u in (1,4,8,16)]+[(p,m,u)for p in (1,2,4,8,16)for m in (0,1)for u in (1,4)]
def build():
    os.umask(0o077)
    k.check()
    require(digest(OBJ)=='b37af5227ba6ab5d2bc02ff1740040b041995b6232adfaa248af499a3f5a9537','nanobind object')
    require(digest(NB.parent/'nanobind-3.1.0-py3-none-any.whl')==
            '96984dbe8154ffb86e653b1b60aaeed6985c710c5e75ad0279eb87943c66292d','dependency changed')
    with tempfile.TemporaryDirectory(dir=D) as tmp:
        out=Path(tmp)
        body=[]
        pins={}
        for dim in (512,2048):
            for width,coefficients,steps in GEOM:
                key=f'{dim}_{width}_{coefficients}_{steps}'
                dest=out/(key+'.spv')
                args=[f'-DK={dim}u',f'-DPACK={width}',f'-DMETA={coefficients}',f'-DU={steps}']
                sp.run(['glslangValidator','-V','--target-env','vulkan1.2','-S','comp',*args,
                        '-o',dest,D/'pack.comp'],check=True,timeout=12)
                sp.run(['spirv-val','--target-env','vulkan1.2',dest],check=True,timeout=10)
                pins[key]=digest(dest)
                values=','.join(hex(t[0])for t in struct.iter_unpack('<I',dest.read_bytes()))
                body.append(f'if(dim=={dim} && pack=={width} && meta=={coefficients} && unroll=={steps})' +
                    '{static constexpr uint32_t words[]={'+values+'}; return {"eyelinux_pack_'+pins[key]+'",words};}')
        (out/'bytecode.h').write_text('\n'.join(body)+'\n')
        paths=['/usr/include/python3.14',NB/'include',NB/'ext/robin_map/include',k.MLX/'include',VK,out]
        sp.run(['g++',*FLAGS,*('-I'+str(p) for p in paths),'-c',D/'pack.cpp','-o',out/'object.o'],check=True,timeout=90)
        lib=k.MLX/'lib'
        dll=out/'eye_pack.so'
        sp.run(['g++','-shared','-fPIC','-Wl,--gc-sections','-Wl,-z,relro,-z,now','-Wl,-rpath,'+str(lib),
                '-o',dll,out/'object.o',OBJ,'-L'+str(lib),'-lmlx'],check=True,timeout=25)
        dll.chmod(0o500)
        receipt=dict(sources={p:digest(D/p)for p in ('pack.cpp','pack.comp','build.py')},
                     shaders=pins,dll=digest(dll))
        dll.replace(D/dll.name)
        (D/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        print(len(pins),'checked SPIR-V modules',receipt['dll'])
if __name__=='__main__':build()
