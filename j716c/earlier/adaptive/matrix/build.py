"""Build the optional team variant privately, against the exact tested SME kernels."""
import os,tempfile,subprocess as sp,json,hashlib
from pathlib import Path
D=Path(__file__).resolve().parent
SOURCE=D.parents[1]/'cpu/matrix'
PIN={'batch.c':'78c847694ccf67216cb8369f929c98b2bc1d1b5986a89c7159f861a60b839b49',
     'sme.c':'9d5b3b37404d224e08673959966861845b581fb576690e965255abc6edb19208',
     'batch.so':'47b0c4ecbd8cc8576d30da37e7a1a2d8bde1d90f03ea76b0b3eccbf3c13c07f8'}
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
PYTHON=Path.home()/'eyelinux/build/night/qvk/bin/python'
def build():
    os.umask(0o077)
    if not all(sha(SOURCE/p)==pin for p,pin in PIN.items()):raise RuntimeError('base inputs changed')
    options=['-O3','-Wall','-Wextra','-Werror','-fPIC','-pthread','-shared','-fvisibility=hidden',
             '-Wl,-z,now,-z,relro,-z,noexecstack','-Wl,--no-undefined','-fstack-protector-strong',
             '-fstack-clash-protection','-mbranch-protection=standard','-D_FORTIFY_SOURCE=3']
    with tempfile.TemporaryDirectory(dir=D)as tmp:
        out=Path(tmp)/'team.so'
        cmd=['/usr/bin/gcc','-mcpu=native',*options,'-I',SOURCE,D/'team.c',SOURCE/'sme.c','-o',out]
        sp.run(cmd,check=True,timeout=30)
        hdr=sp.check_output(['readelf','-lWd',out],text=True,timeout=5)
        if 'GNU_RELRO' not in hdr or 'BIND_NOW' not in hdr or not any('GNU_STACK' in s and ' RW ' in s for s in hdr.splitlines()):
            raise RuntimeError('unexpected team linking')
        out.replace(D/'team.so')
        base=Path(tmp)/'batch.so'
        base.write_bytes((SOURCE/'batch.so').read_bytes())
        base.replace(D/'batch.so')
        receipt=dict(compiler=sp.check_output(['gcc','--version'],text=True).splitlines()[0],flags=options,
                     original=PIN,out={p:sha(D/p)for p in ('team.c','team.so','batch.so','eyelinux_sgemm.py')})
        (D/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        print('Private matrix comparison ready',receipt['out']['team.so'][:16])
if __name__=='__main__':build()
