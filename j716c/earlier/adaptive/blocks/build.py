"""Use the same loop from the local cross-platform harness as a compile-time include."""
import hashlib, json, os, subprocess as sp
from pathlib import Path
D=Path(__file__).resolve().parent
BASE=Path.home()/'eyelinux/benchmarks/match/pace.c'
def sha(data):return hashlib.sha256(data).hexdigest()
if __name__=='__main__':
    os.umask(0o077)
    src=BASE.read_bytes()
    assert sha(src)=='a758a02cbff673893bc562c619772bb98ee58c1df4277511e939d98cc26a8c79'
    block=src[src.index(b'__attribute__((noinline))\nstatic uint32_t block'):src.index(b'static void *cpu_work')]
    flags=['cc','-std=c11','-O3','-Wall','-Wextra','-Werror','-pthread','-fno-loop-interchange',
           '-fopt-info-vec-optimized=loops.txt','pool.c','-o','pool']
    (D/'exact-block.h').write_bytes(b'// SPDX-License-Identifier: MIT\n// From benchmarks/match/pace.c\n'+block)
    (D/'loops.txt').write_bytes(b'')
    sp.run(flags,cwd=D,check=True)
    assert 'exact-block.h:' in (D/'loops.txt').read_text()
    (D/'receipt.json').write_text(json.dumps(dict(command=flags,original=sha(src),worker=sha(block),
            files={name:sha((D/name).read_bytes()) for name in ('pool.c','pool','exact-block.h')}),indent=2)+'\n')
