#!/usr/bin/python3 -IB
"""Generate the local J716c change against the exact, isolated build-58 source."""
from pathlib import Path
import argparse, difflib, hashlib, os, subprocess as sp
HERE=Path(__file__).resolve().parents[1]
SRC=HERE/'lab/linux'
SOURCE='drivers/iommu/apple-dart.c'
SHA='d027332c7d86c3a5342357edc580ff3608fe813f6fdae985f729f985d2763cc3'
OUT=HERE/'patches/0001-j716c-avd-runtime-link.patch'
BEFORE='static struct iommu_device *apple_dart_probe_device(struct device *dev)'
HELPER="""\
static u32 apple_dart_consumer_link_flags(const struct device_node *machine,
\t\t\t\t\t  const struct device_node *consumer,
\t\t\t\t\t  const struct device_node *supplier,
\t\t\t\t\t  bool isp_host)
{
\tu32 flags = DL_FLAG_PM_RUNTIME;

\tif (isp_host)
\t\treturn flags;

\tflags |= DL_FLAG_AUTOREMOVE_SUPPLIER;

\t/*
\t * On J716c the decoder can fail probe before enabling runtime PM
\t * when the optional firmware is absent. Nothing then drops an
\t * initial RPM_ACTIVE reference and avd_sys stays up. As for the
\t * optional ProRes case, let the PM core activate the DART on
\t * consumer resume. The driver probes with the supplier held and
\t * uses pm_runtime_resume_and_get() before starting the firmware.
\t * Keep other consumers and other power topologies unchanged.
\t */
\tif (consumer && supplier && machine &&
\t    of_device_is_compatible(consumer, "apple,t6050-avd") &&
\t    of_device_is_compatible(consumer, "apple,t8142-avd") &&
\t    of_device_is_compatible(supplier, "apple,t6050-dart") &&
\t    of_device_is_compatible(supplier, "apple,t8110-dart") &&
\t    of_device_is_compatible(machine, "apple,j716c"))
\t\treturn flags;

\treturn flags | DL_FLAG_RPM_ACTIVE;
}

"""
OLD="""\
\t\tu32 flags = DL_FLAG_PM_RUNTIME;

\t\tif (!stream_map->dart->isp_host)
\t\t\tflags |= DL_FLAG_AUTOREMOVE_SUPPLIER | DL_FLAG_RPM_ACTIVE;
\t\tif (!device_link_add(dev, stream_map->dart->dev, flags) &&
\t\t    stream_map->dart->isp_host) {
"""
NEW="""\
\t\tstruct apple_dart *dart = stream_map->dart;
\t\tu32 flags;

\t\tflags = apple_dart_consumer_link_flags(of_root, dev->of_node,
\t\t\t\t\t\t       dart->dev->of_node,
\t\t\t\t\t\t       dart->isp_host);
\t\tif (!device_link_add(dev, dart->dev, flags) && dart->isp_host) {
"""
PROLOGUE="""From: Eyelinux local build <local@localhost>
Subject: [PATCH] iommu/apple-dart: avoid an initial active vote for J716c AVD

When apple-avd returns without enabling runtime PM (the optional firmware
is absent on the test laptop), its only supplier link still carries the
initial RPM_ACTIVE vote. Retain the runtime dependency, autoremove and
driver-core probe ordering. Limit this experiment to the tested DT match.

Adapted from the Aurora ProRes handling in commit
aaf52b9d101b7260916cfd6c71e892d7103d83c7. This patch does not backport the
ProRes change. Offline candidate, no hardware validation yet.

"""
def digest(buf):
    return hashlib.sha256(buf).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def save(p,data):
    if p.exists():require(p.read_bytes()==data,'changed: '+str(p))
    else:
        with p.open('xb') as f:f.write(data)
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--apply',action='store_true')
    args=ap.parse_args()
    os.umask(0o077)
    pristine=HERE.parent/'sleep/upstream/src58/linux'/SOURCE
    target=SRC/SOURCE
    require(target.resolve()==target and not target.samefile(pristine) and target.stat().st_nlink==1,
            'Refusing to touch a shared source file')
    raw=pristine.read_bytes()
    require(digest(raw)==SHA,'unexpected driver version')
    old=raw.decode()
    require(old.count(BEFORE)==1 and old.count(OLD)==1,'source mismatch')
    new=old.replace(BEFORE,HELPER+BEFORE).replace(OLD,NEW)
    patch=PROLOGUE+''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),
                    fromfile='a/'+SOURCE,tofile='b/'+SOURCE,n=5))
    save(OUT,patch.encode())
    if target.read_bytes()==raw:
        cmd=['/usr/bin/patch','--batch','--forward','--fuzz=0','-p1','-i',OUT]
        sp.run(cmd+['--dry-run'],cwd=SRC,check=True)
        if not args.apply:return
        sp.run(cmd,cwd=SRC,check=True)
    require(target.read_bytes()==new.encode(),'isolated copy not at expected state')
    # Test the exact function from the patched translation unit in QEMU.
    source=target.read_text()
    start=source.index('static u32 apple_dart_consumer_link_flags(')
    helper=source[start:source.index(BEFORE,start)]
    require(helper==HELPER,'helper differs')
    save(HERE/'src/qpm/link_flags.h',helper.encode())
    print('patch',digest(OUT.read_bytes()),'patched source',digest(target.read_bytes()))
if __name__=='__main__':main()
