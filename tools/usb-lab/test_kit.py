#!/usr/bin/env python3
"""Temporary-directory fixtures only. Never stage or enroll a real object."""
import argparse
import copy
import hashlib
import os
from pathlib import Path
import plistlib
import shlex
import subprocess
import tempfile
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def fixtures():
    def vol(name, dev, group, mount):
        return dict(VolumeName=name, DeviceIdentifier=dev, APFSVolumeGroupID=group, MountPoint=mount,
                    VolumeUUID=str(uuid.uuid4()), Internal=True, APFSContainerReference="disk9")
    group = str(uuid.uuid4())
    system = vol("iLinux Boot Lab", "disk9s2", group, "")
    root = dict(system, DeviceIdentifier="disk9s2s1", VolumeUUID=str(uuid.uuid4()),
                MountPoint="/", APFSSnapshot=True, WritableVolume=False)
    data = vol("Data","disk9s3",group,"/System/Volumes/Data")
    data["WritableVolume"] = True
    original = vol("Macintosh HD", "disk9s5", str(uuid.uuid4()), "")
    rows = [dict(Name=v["VolumeName"], DeviceIdentifier=v["DeviceIdentifier"], Roles=[r],
                 APFSVolumeUUID=v["VolumeUUID"]) for v,r in ((system,"System"),(data,"Data"),(original,"System"))]
    return dict(root=root, data=data, system=system, original=original,
                apfs={"Containers":[dict(ContainerReference="disk9",Volumes=rows)]},
                snapshots={"Snapshots":[dict(SnapshotUUID=root["VolumeUUID"])]})


def run(kit):
    with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
        work=Path(tmp)
        stock=(kit/"stage.sh").read_text()
        guard=stock[:stock.index('main() {')] + 'guard_stock >/dev/null\n)\n'
        guard=guard.replace('/usr/sbin/diskutil', '"$FIX/diskutil"').replace('/usr/bin/bputil','"$FIX/bputil"')
        guard=guard.replace('$(/usr/bin/id -u)', '0').replace('$(/usr/bin/sw_vers -buildVersion)', '26B131')
        guard=guard.replace('$(/usr/sbin/sysctl -n hw.model)', 'Mac17,6')
        (work/"diskutil").write_text('''#!/bin/bash
case "$*" in
 "info -plist /") f=root;;
 "info -plist /System/Volumes/Data") f=data;;
 "info -plist disk9s2") f=system;;
 "info -plist disk9s5") f=original;;
 "apfs list -plist") f=apfs;;
 "apfs listSnapshots -plist disk9s2") f=snapshots;;
 *) exit 3;;
esac
cat "$FIX/$f"
''')
        (work/"bputil").write_text('''#!/bin/bash
if [ "$3" = "$ORIG" ]; then echo "Security Mode: $ORIGMODE"; elif [ "$3" = "$LABGROUP" ]; then
echo "Security Mode: $LABMODE"; echo "Custom boot (coih): $REF"; else exit 3; fi
''')
        for name in ("bputil","diskutil"):
            (work/name).chmod(0o700)
        base=fixtures()
        cases=[("good",None,None,None,True),
               ("wrong running OS","root","VolumeName","Macintosh HD",False),
               ("other data group","data","APFSVolumeGroupID",str(uuid.uuid4()),False),
               ("writable root","root","WritableVolume",True,False),
               ("wrong original","original","VolumeName","Other",False),
               ("incorrect system UUID","system","VolumeUUID",str(uuid.uuid4()),False),
               ("snapshot missing","snapshots","Snapshots",[],False),
               ("original policy","env","ORIGMODE","Reduced",False),
               ("lab policy","env","LABMODE","Permissive",False),
               ("old custom object","env","REF","present",False)]
        for name,which,key,value,expected in cases:
            data=copy.deepcopy(base)
            env=dict(os.environ, FIX=tmp, ORIG=data["original"]["APFSVolumeGroupID"],
                     LABGROUP=data["root"]["APFSVolumeGroupID"],ORIGMODE="Full",LABMODE="Full",REF="absent")
            if which=="env":
                env[key]=value
            elif which:
                data[which][key]=value
            for f,record in data.items():
                (work/f).write_bytes(plistlib.dumps(record))
            result=subprocess.run(["/bin/bash"],input=guard.encode(),env=env,capture_output=True,timeout=12)
            if (result.returncode==0)!=expected or result.stdout:
                raise ValueError(f"Stock guard {name}: {result.stderr[-150:]!r}")
        # Exercise the real one-paste decoder, hash and shell quoting with the
        # privileged stage replaced by a harmless receipt. No sudo or disk writes outside scratch.
        command=shlex.split((kit/"stock-command.txt").read_text())[3]
        start=command.index("t=$(")
        command="set -eu; umask 077; "+command[start:]
        command=command.replace("/private/tmp/ilinux-usb1.",str(work/"decode."))
        command=command.replace('/bin/bash "$t/stage.sh" --stage','printf VERIFIED')
        packed=(kit/"ilinux-usb1.zip").read_bytes()
        for body,ok in ((packed,True),(packed[:-1],False),(packed+b"x",False)):
            with tempfile.TemporaryFile(dir=work) as src:
                src.write(body);src.seek(0)
                proc=subprocess.run(["/bin/bash","-c",command],stdin=src,capture_output=True,timeout=15)
            if (proc.returncode==0)!=ok or (proc.stdout==b"VERIFIED")!=ok or list(work.glob("decode.*")):
                raise ValueError("One-paste decoder or cleanup")
        with zipfile.ZipFile(kit/"ilinux-usb1.zip") as archive:
            assert archive.testzip() is None
            assert hashlib.sha256(archive.read("enroll.sh")).hexdigest() in (kit/"recovery-command.txt").read_text()
        # Reuse previous paired Recovery and decoder exercises on the rendered scripts.
        base=ROOT/"tools/ram1-enrollment"
        (work/"enroll_recovery_v3.sh").write_bytes((kit/"enroll.sh").read_bytes())
        for name in ("enroll_recovery_v2.sh","test_enroll_recovery_v3.py","test_classifier.py"):
            s=(base/name).read_text().replace("RAM1","USB1").replace("ram1","usb1")
            s=s.replace("5a8f3d059a89392c7baad2d56bc53be4b017468df4370a7406daa5148337b578",
                        "69f90c75f7ba2bb201d90061b235e414db2aacbecd6d474e388afa8122ff9e59")
            (work/name).write_text(s)
        (work/"build_classifier.py").write_bytes((kit/"build_classifier.py").read_bytes())
        subprocess.run(["/usr/bin/python3","-IB",str(work/"test_enroll_recovery_v3.py"),"-q"],check=True)
        subprocess.run(["/usr/bin/python3","-IB",str(work/"test_classifier.py"),"--candidate",
                        str(ROOT/"build/j716c-ram2-upstream-comparison/usb-stage1-layout-only.macho"),
                        "--classifier",str(kit/"classifier/usb1-classify"),"-q"],check=True)
    print("10 stock role/policy cases, 3 one-paste cases, Recovery and classifier suites passed")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("kit",type=Path)
    run(p.parse_args().kit.resolve())
