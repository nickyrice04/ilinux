#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Rehearse the private RAM package in VZ, then boot positive/negative SSD controls."""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BUILD = ROOT / "build"
JOBS = ROOT / "virtualization/jobs"
HOST = runpy.run_path(str(JOBS / "098-j716c-omarchy-root/run-host.py"))
PAIR = JOBS / "099-aura-usb-offline"
KERNEL = BUILD / "j716c-usb-no-block-v2/job/out"
STOCK = BUILD / "j716c-community-kernel/build-v4/job/out/Image"
COMPARISON = BUILD / "j716c-ram2-upstream-comparison"


def sha(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def kernel_receipt():
    image=(KERNEL/"Image").read_bytes()
    start=image.index(b"IKCFG_ST\x1f\x8b")+len(b"IKCFG_ST")
    decoder=zlib.decompressobj(31)
    config=decoder.decompress(image[start:],2**20)
    if not decoder.eof or not decoder.unused_data.startswith(b"IKCFG_ED") or config!=(KERNEL/"kernel.config").read_bytes():
        raise ValueError("Linked config differs from build")
    flags=set(config.splitlines())
    if any(b"CONFIG_"+name+b"="+v in flags for name in (b"BLOCK",b"MODULES",b"DEVMEM",b"NVME_CORE",b"NVME_APPLE",b"BLK_DEV_NVME",b"VIRTIO_BLK",b"APPLE_SEP") for v in (b"m",b"y")):
        raise ValueError("Unexpected storage, module or physical memory interface")
    if not {b"CONFIG_SMP=y",b"CONFIG_ARM64_16K_PAGES=y",b"CONFIG_BLK_DEV_INITRD=y",b"CONFIG_RD_GZIP=y"} <= flags:
        raise ValueError("Diagnostic capabilities missing")
    return {"image_sha256":sha(KERNEL/"Image"),"embedded_config_sha256":hashlib.sha256(config).hexdigest()}


def prepare(out):
    job=out/"job"; inputs=out/"inputs"; stages=out/"stages"
    for d in (job,inputs,stages):
        d.mkdir(mode=0o700)
    pins=[]
    def bind(path,dest,guest,expected):
        if sha(path)!=expected:
            raise ValueError("Changed input: "+path.name)
        dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        os.link(path,dest)
        pins.append(f"{expected}  {guest}")
    old=PAIR/"inputs.sha256"
    old_pins={path:pin for pin,path in (line.split("  ") for line in old.read_text().splitlines())}
    stage1=COMPARISON/"run3/job/out/cc-stage1"
    for name,pin in {
        "aura.bin":"ad423526e750aa497ba3843243e2c7c644c5d245b57b87624327b35065ae1c3f",
        "aura-raw.elf":"caa2b7125eae52ae0d4597971e594ebcf75bc4693cb9d0f0adcb520a9ec7d389",
        "build_tag.h":"d4a9207f4a3bff27906b096c1702a699d03bf464016b29da1ef27a9cd03eec2b",
    }.items():
        bind(stage1/name,stages/"stage1"/name,"/mnt/aura-build/stage1/"+name,pin)
    for guest,pin in old_pins.items():
        if "/graphics-stage2/" in guest:
            name=Path(guest).name
            bind(BUILD/"j716c-community-graphics/build-v1/job/out/aura/graphics-stage2"/name,
                 stages/"graphics-stage2"/name,guest,pin)
        elif guest.startswith("/mnt/test-wheels/"):
            pins.append(f"{pin}  {guest}")
        elif guest.startswith("/mnt/aura-source/"):
            bind(BUILD/"community31ay-inputs"/Path(guest).name,inputs/"source.tar.gz","/mnt/inputs/source.tar.gz",pin)
    receipt=kernel_receipt()
    bind(KERNEL/"Image",inputs/"Image","/mnt/inputs/Image",receipt["image_sha256"])
    bind(BUILD/"j716c-inline-candidate-ram2-v2/inputs/t6050-j716c-diagnostic.PRIVATE.dtb",inputs/"diagnostic.dtb",
         "/mnt/inputs/diagnostic.dtb","541e7e9c0933c3ca8b7e1df2e992bba86444bb5fb6b8a0a5ad43b62739a547bb")
    (job/"inputs.sha256").write_text("\n".join(pins)+"\n")
    if (job/"inputs.sha256").read_bytes() != (PAIR/"usb1-inputs.sha256").read_bytes():
        raise ValueError("Input set differs from the USB1 review manifest")
    dt_check = subprocess.run([os.sys.executable, "-IB", str(HERE/"check_handoff_dt.py"),
                               str(inputs/"diagnostic.dtb")], check=True, capture_output=True)
    receipt["supplied_dtb"] = json.loads(dt_check.stdout)
    for name in ("test_retained_aura.py","rehearse_usb.py","usb_integrity.py"):
        shutil.copyfile(PAIR/name,job/name)
    for name in ("storage_census.h","assemble_usb.py"):
        shutil.copyfile(HERE/name,job/name)
    for name in ("direct31ai/transport/inline.py","direct31ah/linux/fdt_read.py","direct31ah/linux/check_dtb.py"):
        dest=job/"tree/kernel/experiments"/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/"kernel/experiments"/name,dest)
    shutil.copyfile(ROOT/"kernel/experiments/direct31ah/linux/make_initramfs.py",job/"make_initramfs.py")
    evidence=ROOT/"kernel/experiments/j716c-inline-collector/evidence.h"
    collector=BUILD/"j716c-inline-collector-v3/job/out/collector.c"
    if sha(collector)!="be09e5400d6ec186577c3adeb459881788d5ef05dd814dae5341a9f7c646e061" or sha(evidence)!="5908543b3c67d53942e648d691f25d1a1ff9641ebcc215c51654f4a4fab4ec4f":
        raise ValueError("Collector baseline changed")
    (job/"evidence.h").write_text(evidence.read_text().replace("J716C-26B131-RAM1", "J716C-26B131-USB1"))
    text=collector.read_text().replace('#include "evidence.h"','#include "evidence.h"\n#include "storage_census.h"')
    if text.count("    j716c_begin(native);")!=1:
        raise ValueError("PID 1 hook changed")
    (job/"collector.c").write_text(text.replace("    j716c_begin(native);","    j716c_begin(native);\n    observe_storage(vm && !native);"))
    shutil.copyfile(HERE/"usb_guest.sh",job/"run.sh")
    (job/"run.sh").chmod(0o700)
    return receipt


def controls(out):
    guest=out/"job/out"
    root=guest/"initramfs.cpio.gz"
    vm=HOST["VM"]/"bin/vzrun"
    disks=[out/"fake-virtio.img",out/"fake-nvme.img"]
    for path in disks:
        with path.open("xb") as f:
            f.write(b"synthetic non-filesystem canary\n")
            f.truncate(4*1024**2)
    before=list(map(sha,disks))
    report={}
    if sha(STOCK)!="623256d6cb8eeaf9c718a382a2bce59de7ab0b3ffb7c2d399cffc4a979292eae":
        raise ValueError("Unqualified positive control")
    for name,kernel,seconds in (("stock",STOCK,15),("ram-only",KERNEL/"Image",80)):
        log=out/(name+".log")
        cmd=[str(vm),"--cpus","4","--mem","4","--no-net","--kernel",str(kernel),"--initrd",str(root),
             "--disk",str(disks[0]),"--disk",str(disks[1]),"--nvme","--cmdline",
             "console=hvc0 rdinit=/init ilinux-j716c-ram1.vmcontrol=1 quiet loglevel=3"]
        try:
            HOST["launch"](cmd,log,seconds)
            raise ValueError("Guest exited unexpectedly")
        except subprocess.TimeoutExpired:
            pass
        text=log.read_text(errors="replace")
        rows=set(re.findall(r"USB1 STORAGE block_class=(-?\d+) block_numbers=(-?\d+)",text))
        if len(rows)!=1:
            raise ValueError("Missing or conflicting block census: "+name)
        counts=tuple(map(int,rows.pop()))
        devices = set(re.findall(r"USB1 VIRTUAL DISKS virtio=([01]) nvme=([01])", text))
        if len(devices) != 1:
            raise ValueError("Missing or conflicting virtual-disk identities: " + name)
        virtio, nvme = map(int, devices.pop())
        if name=="stock":
            good=min(counts)>0 and (virtio or nvme) and "USB1 STORAGE STOP" in text
        else:
            good=(counts==(0,0) and (virtio, nvme)==(0,0) and "COLLECTION_COMPLETE_NO_REBOOT" in text and
                  "64 MiB RAM checksum PASS" in text and "workers passed 4" in text and
                  "Worker check PASS    Worker timers PASS" in text)
        if not good or before!=list(map(sha,disks)):
            raise ValueError("Storage/guest acceptance failed: "+name)
        report[name]={"block_class":counts[0],"block_numbers":counts[1],"virtual_virtio_disk":bool(virtio),
                      "virtual_nvme_namespace":bool(nvme),"canaries_unchanged":True}
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    args=parser.parse_args()
    if not re.fullmatch(r"usb1-integration-[a-z0-9-]+",args.output):
        parser.error("Choose a fresh usb1-integration-* output name")
    out=BUILD/args.output
    out.mkdir(mode=0o700)
    result=prepare(out)
    with ExitStack() as locks:
        for repo in (ROOT,HOST["SIBLING"]):
            for name in ("quiet","vm"):
                HOST["lock"](repo,name,"acquire")
                locks.callback(HOST["lock"],repo,name,"release")
        if subprocess.run(["/usr/bin/pgrep","-x","vzrun"],stdout=subprocess.DEVNULL).returncode!=1:
            raise RuntimeError("Another VM is active")
        vm=HOST["VM"]
        cmd=["/usr/bin/caffeinate","-i",str(vm/"bin/vzrun"),"--cpus","4","--mem","6","--no-net",
             "--kernel",str(vm/"images/alarm/Image-7.1.6-vzrun2-pkg"),"--cmdline",
             "console=hvc0 root=/dev/vda rootflags=subvol=@ rw rootwait quiet loglevel=3",
             "--disk",str(vm/"images/alarm/root-btrfs.img"),"--share",str(out/"job")+":job",
             "--share",str(out/"inputs")+":inputs:ro","--share",str(out/"stages")+":aura-build:ro",
             "--share",str(BUILD/"j716c-aura-transport-inputs")+":test-wheels:ro"]
        if HOST["launch"](cmd,out/"console.log",260) or (out/"job/out/exit.txt").read_text().strip()!="0":
            raise ValueError("Offline transfer VM failed")
        result["controls"]=controls(out)
    result.update(replay=json.loads((out/"job/out/replay.json").read_text()),
                  package=json.loads((out/"job/out/package.json").read_text()),native_tested=False)
    (out/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result))


if __name__=="__main__":
    main()
