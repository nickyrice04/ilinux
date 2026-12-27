#!/usr/bin/python3 -IB
"""Build both raw J716c DTBs with one set of headers. No hardware access or boot-file operations."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import build,tree,series
from tree import BOARD,check,sha
SIGNAL='5bcfc3c98ddeb637abfcd0bc14fcc4599182b58ca66c68198f99395126e62bc3'
CONFIG='b82c459a070db3f73f80099db0015fe43f57888b204c1b91e9304b277d41f6fb'
DTS='arch/arm64/boot/dts/apple/t6050-j716c.dts'
PREPARED=HERE/'prepare'
FLAGS=['-Wno-'+k for k in ('unique_unit_address','unit_address_vs_reg','avoid_unnecessary_addr_size',
                          'alias_paths','interrupt_map','simple_bus_reg')]


def sources(root):
    info,=[r for r in tree.records() if r['path']==DTS]
    base=series.data(info['base'])
    patched=(root/'linux'/DTS).read_bytes()
    check(tree.blob(patched)==info['result'] and patched!=base,'unexpected board source')
    return base,patched


def qualify(a,b):
    control=(tree.ORIGIN/'dtbs'/BOARD).read_bytes()
    candidate=(PREPARED/BOARD).read_bytes()
    check(hashlib.sha256(a).hexdigest()==tree.STAMP and a==control,'reconstructed stock board mismatch')
    check(hashlib.sha256(b).hexdigest()==SIGNAL and b==candidate,'reconstructed local board mismatch')
    check(a!=b and sha(PREPARED/'config')==CONFIG,'preparation drift')


def proof(root):
    build.verify_inputs(root)
    build.ready(root)
    check(sha(root/'out/.config')==CONFIG and
          sha(root/'out/arch/arm64/boot/dts/apple'/BOARD)==SIGNAL,'build output drift')
    env=build.environment(root)
    directory=(root/'linux'/DTS).parent
    common=root/'linux/scripts/dtc/include-prefixes'
    dtc=root/'out/scripts/dtc/dtc'
    check(dtc.resolve()==dtc and dtc.is_file(),'host compiler')
    receipt=dict(base_release=tree.STOCK,local_release=tree.REL,source_sha256=tree.ARCHIVE,
                 configuration=CONFIG,compiler=sha(dtc),program=sha(Path(__file__)),rows=[])
    dtbs=[]
    with tempfile.TemporaryDirectory(prefix='twins-',dir=root/'tmp') as tmp:
        inputs=Path(tmp)/'board.dts'
        generated=Path(tmp)/'board.pp'
        output=Path(tmp)/'board.dtb'
        for name,data in zip(('stock','local'),sources(root)):
            inputs.write_bytes(data)
            c=build.job(root,env,'cpp-'+name,
                        ['clang','-E','-nostdinc','-iquote',directory,'-I',common,'-undef','-D__DTS__',
                         '-x','assembler-with-cpp','-o',generated,inputs])
            d=build.job(root,env,'dtc-'+name,
                        [dtc,'-o',output,'-b','0','-i',directory,'-i',common,*FLAGS,generated])
            dtbs.append(output.read_bytes())
            receipt['rows'].append(dict(name=name,dts=sha(inputs),dtb=sha(output),size=len(dtbs[-1]),
                                        logs=[p.name for p in [c,d]]))
            generated.unlink()
            output.unlink()
        qualify(*dtbs)
    return receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work',type=Path)
    r=parser.parse_args().work
    os.umask(0o077)
    tree.identity()
    with tree.lock(r),build.exclusive():
        report=proof(r)
        with tempfile.NamedTemporaryFile('w',dir=tree.ROOT/'logs',prefix='boards-',suffix='.json',
                                         delete=False) as f:
            json.dump(report,f,indent=2)
            f.write('\n')
            print('Matched stock and candidate DTBs exactly',f.name)


if __name__=='__main__':main()
