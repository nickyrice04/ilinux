"""Build the opt-in GPU comparison against the pinned wheel and previously checked nanobind object."""
from pathlib import Path
import hashlib, json, os, struct, subprocess as sp, sys, tempfile
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parents[1]/'qwen'))
import kernels as k
from verified import LAB,require
NB=LAB/'q8/dep/nanobind'
OBJ=LAB/'q8/nb.o'
VK=LAB.parent/'match/submit/vulkan/include'
FLAGS=['-std=c++20','-fPIC','-O2','-DNDEBUG','-ffunction-sections','-fdata-sections','-fvisibility=hidden',
       '-fno-strict-aliasing','-fvisibility-inlines-hidden','-DNB_DOMAIN=mlx']
GEOM=[(1,64),(1,256),(2,64),(2,128),(2,256),(2,512),(4,128),(4,256)]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def build():
    os.umask(0o077)
    k.check()
    require(digest(OBJ)=='b37af5227ba6ab5d2bc02ff1740040b041995b6232adfaa248af499a3f5a9537','nanobind object differs')
    require(digest(NB.parent/'nanobind-3.1.0-py3-none-any.whl')==
            '96984dbe8154ffb86e653b1b60aaeed6985c710c5e75ad0279eb87943c66292d','dependency changed')
    with tempfile.TemporaryDirectory(dir=D) as tmp:
        out=Path(tmp)
        body=[]
        pins={}
        for batch in [1,2,3,4]:
            for rows,threads in GEOM:
                key=f'{batch}_{rows}_{threads}'
                dest=out/(key+'.spv')
                sp.run(['glslangValidator','-V','--target-env','vulkan1.2','-S','comp',f'-DB={batch}u',
                        f'-DR={rows}u',f'-DWG={threads}','-o',dest,D/'dense.comp'],check=True,timeout=9,stdout=sp.PIPE)
                sp.run(['spirv-val','--target-env','vulkan1.2',dest],check=True,timeout=6)
                pins[key]=digest(dest)
                values=','.join(hex(t[0])for t in struct.iter_unpack('<I',dest.read_bytes()))
                body.append(f'if(batch=={batch} && rows=={rows} && size=={threads})' +
                    '{static constexpr uint32_t words[]={'+values+'}; return {"eyelinux_dense_'+pins[key]+'",words};}')
        (out/'bytecode.h').write_text('\n'.join(body)+'\n')
        paths=['/usr/include/python3.14',NB/'include',NB/'ext/robin_map/include',k.MLX/'include',VK,out]
        sp.run(['g++',*FLAGS,*('-I'+str(p) for p in paths),'-c',D/'dense.cpp','-o',out/'object.o'],check=True,timeout=90)
        lib=k.MLX/'lib'
        dll=out/'eye_dense.so'
        sp.run(['g++','-shared','-fPIC','-Wl,--gc-sections','-Wl,-z,relro,-z,now','-Wl,-rpath,'+str(lib),
                '-o',dll,out/'object.o',OBJ,'-L'+str(lib),'-lmlx'],check=True,timeout=25)
        dll.chmod(0o500)
        receipt=dict(sources={p:digest(D/p)for p in ('dense.cpp','dense.comp','build.py')},
                     shaders=pins,dll=digest(dll))
        dll.replace(D/dll.name)
        (D/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        print(len(pins),'checked SPIR-V modules',receipt['dll'])
if __name__=='__main__':build()
