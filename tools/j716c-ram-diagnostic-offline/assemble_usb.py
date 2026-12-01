# SPDX-License-Identifier: GPL-2.0-only
"""Guest-only: compose the SSD-excluded diagnostic with existing project formatters."""
import json
from pathlib import Path
import runpy
import struct
import sys

j,out=map(Path,sys.argv[1:])
inline=runpy.run_path(str(j/'tree/kernel/experiments/direct31ai/transport/inline.py'))
make=inline['make_payload']
make.__globals__['BOOTARGS']='console=tty0 earlycon keep_bootcon rdinit=/init ro loglevel=4 panic=0'
image=Path('/mnt/inputs/Image').read_bytes()
dt=Path('/mnt/inputs/diagnostic.dtb').read_bytes()
root=(out/'initramfs.cpio.gz').read_bytes()
stage=Path('/mnt/aura-build/graphics-stage2/aura.bin').read_bytes()
if struct.unpack_from('<8sIIQQ',stage,0x808)!=(b'AURALOAD',1,1,len(stage),0):
    raise ValueError('Unqualified Stage 2 header')
package=stage + make(image,dt,root)
if len(package)>inline['MAX_RAW']:
    raise ValueError('Unqualified package extent')
with (out/'diagnostic-stage2.bin').open('xb') as f:
    f.write(package)
if (out/'diagnostic-stage2.bin').read_bytes()!=package:
    raise ValueError('Package readback failed')
pins={name:inline['digest'](data) for name,data in
      [('kernel',image),('dt',dt),('initramfs',root),('stage2',stage),('package',package)]}
(out/'package.json').write_text(json.dumps(dict(bytes=len(package),sha256=pins),indent=2)+'\n')
