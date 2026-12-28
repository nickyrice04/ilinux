#!/usr/bin/env python3
"""Start the real kernel 100 with the bundle's own start-up image and the trial's own command line in a virtual machine.

The guest has a pretend NVMe drive with the same layout (partition ID, btrfs, subvolume @). Nothing of the host is
reachable, no network. It has no Apple hardware: this proves the start-up path, the driver files and the restart after a
crash, not the hardware. Result: tests/results/vm-boot.txt. About a minute, hold the lab lock."""
import hashlib, os, re, shutil, subprocess as sp, sys, time
from pathlib import Path
N = Path(__file__).resolve().parents[2]; SUMMIT = N.parents[1]; W = N / "work/vm"; REL = "7.3.0-1-100-eye1-ARCH"; B = N / "kt/bundles/eye100e"
QEMU = SUMMIT / "sleep/build/qemu-src/build/qemu-system-aarch64"; LIB = SUMMIT / "toolchain/root/usr/lib"
sys.path.insert(0, str(N / "kt")); from ktrial import bootchain as bc, bundle as bu
def run(*a, **k): return sp.run([str(x) for x in a], check=True, stdout=sp.PIPE, stderr=sp.PIPE, text=True, timeout=100, **k).stdout
shutil.rmtree(W, ignore_errors=True); root = W / "root"; at = root / "@"
for d in ("m", "proc", "sys", "dev", "run", "usr/lib/systemd"): (at / d).mkdir(parents=True)
(at / "mark").write_text("pretend root, subvolume @\n")
run("gcc", "-static", "-O2", "-Wall", "-Wextra", "-Werror", "-o", at / "usr/lib/systemd/systemd", N / "tests/vm/init.c")
mods = B / f"root/usr/lib/modules/{REL}"
view = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/usr/lib/modules", "--ro-bind", mods, f"/usr/lib/modules/{REL}", "--unshare-net"]
want = [l.split()[0] for l in open("/proc/modules")] + ["drm_aurora"]; order = []
for m in want:
    out = sp.run([str(x) for x in [*view, "modprobe", "-S", REL, "--ignore-install", "--show-depends", m]], capture_output=True, text=True).stdout
    for l in out.splitlines():
        if l.startswith("insmod "):
            p, *args = l.split()[1:]; rel = p.split(REL + "/", 1)[1]; entry = (rel, " ".join(args))
            if rel not in [o[0] for o in order]: order.append(entry)
for i, (rel, _) in enumerate(order): shutil.copyfile(mods / rel, at / "m" / f"{i:03d}-{Path(rel).name}")
(at / "m/order").write_text("".join(f"/m/{i:03d}-{Path(r).name} {a}".rstrip() + "\n" for i, (r, a) in enumerate(order)))
words = bc.parse_stage2(bu.load(B).loader("guarded-sep")).bootargs; part = next(w for w in words if w.startswith("root=PARTUUID=")).split("=", 2)[2]
run("mkfs.btrfs", "-q", "--rootdir", root, "--subvol", "rw:@", W / "fs.img")
size = (W / "fs.img").stat().st_size; disk = W / "disk.img"
with open(disk, "wb") as f: f.truncate(size + (4 << 20))
sp.run(["sfdisk", "-q", str(disk)], input=f"label: gpt\nstart=2048,size={size // 512},uuid={part}\n", text=True, check=True, stdout=sp.DEVNULL)
with open(disk, "r+b") as f: f.seek(1 << 20); shutil.copyfileobj(open(W / "fs.img", "rb"), f, 1 << 20)
import gzip; (W / "Image").write_bytes(gzip.decompress((B / "efi/aurora/eye100e/Image.gz").read_bytes()))
line = " ".join(w for w in words if not w.startswith(("console=", "earlycon", "quiet", "loglevel="))) + " console=ttyAMA0 loglevel=7"
# The processor clock driver, which the fan and graphics drivers need, wants an Apple machine with a clock group: one made of guest memory.
FAKE = """
/ { reserved-memory { #address-cells = <2>; #size-cells = <2>; ranges; clocks@90000000 { reg = <0 0x90000000 0 0x10000>; no-map; }; };
  fakeperf: performance-controller@90000000 { compatible = "apple,t8103-cluster-cpufreq"; reg = <0 0x90000000 0 0x1000>; #performance-domain-cells = <0>; };
  fakeopp: opp-table { compatible = "operating-points-v2"; opp-shared; opp01 { opp-hz = /bits/ 64 <600000000>; opp-level = <1>; }; opp02 { opp-hz = /bits/ 64 <1200000000>; opp-level = <2>; }; }; };
""" + "".join(f"&{{/cpus/cpu@{i}}} {{ performance-domains = <&fakeperf>; operating-points-v2 = <&fakeopp>; }};\n" for i in range(4))
qenv = {"PATH": "/usr/bin", "LD_LIBRARY_PATH": str(LIB)}; DTC = SUMMIT / "toolchain/root/usr/bin/dtc"
run(QEMU, "-M", f"virt,gic-version=3,dumpdtb={W}/virt.dtb", "-cpu", "max,pauth-impdef=on", "-smp", "4", "-m", "3072", "-display", "none", "-nodefaults", "-net", "none")
dts = run(DTC, "-q", "-I", "dtb", "-O", "dts", W / "virt.dtb", env=qenv); old = 'compatible = "linux,dummy-virt";'; assert dts.count(old) == 1
(W / "guest.dts").write_text(dts.replace(old, 'compatible = "linux,dummy-virt", "apple,arm-platform";') + FAKE); run(DTC, "-q", "-I", "dts", "-O", "dtb", "-o", W / "guest.dtb", W / "guest.dts", env=qenv)
cmd = ["nice", "-n", "15", "bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL", "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--clearenv",
       "--ro-bind", QEMU, "/vm", "--ro-bind", W / "Image", "/Image", "--ro-bind", B / "efi/aurora/eye100e/initramfs.cpio.gz", "/initrd", "--ro-bind", W / "guest.dtb", "/dtb", "--bind", disk, "/disk", "--", "/vm", "-dtb", "/dtb", "-device", "loader,addr=0x90000050,data=0x11,data-len=4", "-M", "virt,gic-version=3", "-cpu", "max,pauth-impdef=on", "-smp", "4", "-m", "3072",
       "-accel", "tcg,thread=multi", "-nodefaults", "-no-user-config", "-net", "none", "-display", "none", "-monitor", "none", "-no-reboot", "-serial", "stdio", "-kernel", "/Image", "-initrd", "/initrd",
       "-drive", "file=/disk,format=raw,if=none,id=d", "-device", "nvme,drive=d,serial=pretend", "-append", line]
t = time.time()
try: r = sp.run([str(c) for c in cmd], stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=160); log, code = r.stdout, r.returncode
except sp.TimeoutExpired as e: log, code = e.stdout or b"", "timeout"
text = log.decode(errors="replace").replace("\r", ""); (N / "tests/results/vm-boot.log").write_text(text)
said = [l.split("T ", 1)[1] for l in text.splitlines() if re.match(r"(\[[ .\d]+\] )?T ", l)]; before = text.split("T crashing on purpose")[0]; after = text[len(before):]
bad = [l for l in before.splitlines() if "ommand line" not in l and not re.match(r"(\[[ .\d]+\] )?T ", l) and re.search(r"WARNING:|\bBUG\b|Oops|panic|Unable to handle|cut here|UBSAN|refcount_t|Unknown symbol|disagrees|insmod .* failed", l)]
stamps = [float(x) for x in re.findall(r"^\[ *([\d.]+)\]", after, re.M)]
checks = {"kernel 100 started": f"release: {REL}" in said, "its own start-up image found the drive and the subvolume": "root: pretend root, subvolume @" in said, "restart after a crash is set to 10 s": "panic: 10" in said,
          "the 15 minute return is set": "watchdog open_timeout: 900" in said, "sleep test modes are there": any(s.startswith("pm_test: [none]") for s in said), "every driver file loads": any(re.match(r"drivers loaded: \d+, not loaded: 0$", s) for s in said),
          "the Touch ID driver takes this Mac's settings (record guard on)": any(r.endswith("apple-sep.ko") and "xart_guard=1" in a for r, a in order) and "unknown parameter" not in before, "the new graphics driver is among them": "drm_aurora loaded: 1" in said or any(s.startswith("drm_aurora in use by") for s in said), "no kernel warning before the crash": not bad, "the crash restarted the machine by itself": code == 0 and "Rebooting in 10 seconds" in after}
out = [f"{'ok  ' if v else 'FAIL'} {k}" for k, v in checks.items()] + ["", f"{len(order)} driver files, {time.time() - t:.0f} s, exit {code}, image {hashlib.sha256((W / 'Image').read_bytes()).hexdigest()[:16]}"] + ["  " + s for s in said if "command line" not in s] + ["  kernel: " + b for b in bad[:20]]
(N / "tests/results/vm-boot.txt").write_text("\n".join(out) + "\n"); print("\n".join(out)); shutil.rmtree(W); sys.exit(not all(checks.values()))
