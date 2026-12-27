#!/usr/bin/env python3
"""Run a trackpad driver in a virtual machine with the installed kernel 58, the installed udev, modprobe and libinput.

usage: vm.py NAME MODULE.ko|installed [--fuzz N] [--seed N] [--dt PROPS] [--board COMPATIBLE] [--rule RULE.conf --file MODULE.ko] [--tap]
Result: out/NAME.log.  The machine has a made-up trackpad and keyboard (feed/), no network and no real hardware.
Its clock counts instructions, so every run has the same timing.
--rule: install the driver the way apply.sh does, beside the original, instead of loading it by hand.
"""
import argparse, os, re, subprocess as sp, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scenes
SUMMIT = HERE.parents[2]
REL = '7.3.0-1-58-ARCH'
MODS = Path('/usr/lib/modules')/REL
QEMU = SUMMIT/'sleep/build/qemu-src/build/qemu-system-aarch64'
DTC, LIB = SUMMIT/'toolchain/root/usr/bin/dtc', SUMMIT/'toolchain/root/usr/lib'
OUT = HERE/'out'

INIT = '''#!/usr/bin/bash
export PATH=/usr/bin LD_BIND_NOW=1
mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t devtmpfs dev /dev; mkdir -p /run/udev /tmp /dev/shm
exec </dev/console >/dev/console 2>&1
echo 3 > /proc/sys/kernel/printk
/usr/lib/systemd/systemd-udevd --daemon
insmod /t/feed.ko
udevadm trigger --action=add --subsystem-match=hid --subsystem-match=input; udevadm settle -t 20
id=$(od -An -tx1 -j16 /sys/module/hid_magicmouse/notes/.note.gnu.build-id 2>/dev/null | tr -d ' \\n')
echo "T release=$(uname -r) driver=${id:-none} tainted=$(cat /proc/sys/kernel/tainted) palmfile=$(cat /sys/module/hid_magicmouse/taint 2>/dev/null)"
for d in /sys/bus/hid/devices/*; do echo "T bound $(cat $d/uevent | grep HID_NAME) $(basename $(readlink $d/driver))"; done
udevadm info -q property /sys/class/input/input*/event* | grep -E '^(ID_INPUT|ID_INTEG|LIBINPUT)' | sed 's/^/T udev /'
/t/guest
dmesg | grep -iE 'magicmouse|WARNING:|BUG|Oops|Call trace|Unknown symbol|disagrees|refcount|slab' | sed 's/^/K /'
echo "T end tainted=$(cat /proc/sys/kernel/tainted)"
sync; sleep 0.3; echo o > /proc/sysrq-trigger; sleep 5
'''

def run(*a, **k): return sp.run([str(x) for x in a], check=True, stdout=sp.PIPE, stderr=sp.PIPE, timeout=60, **k).stdout

def cpio(files):
    out, ino = bytearray(), 1
    for name, mode, data in [*files, ('TRAILER!!!', 0, b'')]:
        n = name.encode() + b'\0'
        out += b'070701' + b''.join(b'%08X' % v for v in (ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(n), 0)) + n
        out += b'\0' * (-len(out) % 4); out += data; out += b'\0' * (-len(out) % 4); ino += 1
    return bytes(out)

def closure(paths):
    seen, todo = {}, [Path(p) for p in paths]
    while todo:
        p = todo.pop()
        if str(p) in seen: continue
        seen[str(p)] = p.resolve().read_bytes()
        for m in re.findall(r'(/\S+\.so\S*)', sp.run(['ldd', str(p)], stdout=sp.PIPE, stderr=sp.DEVNULL).stdout.decode()):
            todo.append(Path('/usr' + m) if m.startswith('/lib/') else Path(m))
    return seen

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('name'); ap.add_argument('module')
    ap.add_argument('--fuzz', type=int, default=0); ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--dt', default=''); ap.add_argument('--board', default='apple,j716c')
    ap.add_argument('--rule'); ap.add_argument('--file'); ap.add_argument('--tap', action='store_true')
    ap.add_argument('--no-scenes', action='store_true'); ap.add_argument('--quirk'); ap.add_argument('--garbage', type=int, default=0); ap.add_argument('--script')
    o = ap.parse_args(); OUT.mkdir(exist_ok=True)
    files = {}
    def put(path, data, mode=0o100755): files[path.lstrip('/')] = (mode, data)
    for p, d in closure(['/usr/bin/' + x for x in 'bash mount mkdir sleep sync cat grep sed od tr uname basename readlink dmesg kmod udevadm'.split()]
                        + ['/usr/lib/systemd/systemd-udevd', '/usr/lib/udev/libinput-device-group', '/usr/lib/udev/libinput-fuzz-extract',
                           '/usr/lib/udev/libinput-fuzz-to-zero', '/usr/lib/libinput.so.10', '/usr/lib/libkmod.so.2', str(HERE/'guest')]).items():
        put('/t/guest' if p.endswith('tests/guest') else p, d)
    for x in ('insmod', 'modprobe'): put('/usr/bin/' + x, b'kmod', 0o120777)
    put('/usr/bin/sh', b'bash', 0o120777)
    for d in ('/usr/lib/udev/rules.d', '/usr/share/libinput'):
        for f in Path(d).iterdir(): put(str(f), f.read_bytes(), 0o100644)
    put('/usr/lib/udev/hwdb.bin', Path('/usr/lib/udev/hwdb.bin').read_bytes(), 0o100644)
    for n in ('passwd', 'group'): put('/etc/' + n, Path('/etc/' + n).read_bytes() if n == 'group' else b'root:x:0:0::/:/usr/bin/sh\n', 0o100644)
    put('/etc/modprobe.d/x', b'', 0o100644)
    # the module folder as it is on this machine: index files and the four modules this needs
    for f in MODS.glob('modules.*'): put(str(f), f.read_bytes(), 0o100644)
    for n in ('hid-magicmouse', 'hid-apple-mtp-haptic', 'hid-apple', 'uinput'):
        for f in MODS.glob(f'kernel/**/{n}.ko'): put(str(f), f.read_bytes(), 0o100644)
    if o.rule:
        put('/etc/modprobe.d/eyelinux-palm.conf', Path(o.rule).read_bytes(), 0o100644)
        if o.file: put(f'/usr/local/lib/eyelinux-palm/{REL}/hid-magicmouse.ko', Path(o.file).read_bytes(), 0o100644)
    elif o.module != 'installed':
        # same name, same place: this run simply has another driver where the original sits
        put(str(MODS/'kernel/drivers/hid/hid-magicmouse.ko'), Path(o.module).read_bytes(), 0o100644)
    if o.quirk: put('/etc/libinput/local-overrides.quirks', f'[Test]\nMatchUdevType=touchpad\nMatchName=Apple*MTP*\nMatchVendor=0x05AC\nAttrPalmSizeThreshold={o.quirk}\n'.encode(), 0o100644)
    put('/t/feed.ko', (HERE/'feed/feed.ko').read_bytes(), 0o100644)
    put('/t/scenes', b'' if o.no_scenes else (scenes.garbage(o.garbage, o.seed) if o.garbage else scenes.text(o.fuzz, o.seed)).encode(), 0o100644)
    if o.script:   # the real apply, check and undo scripts, at their real place, with a stand-in for sudo
        P = HERE.parent
        for f in ('lib.sh', 'apply.sh', 'check.sh', 'undo.sh', 'eyelinux-palm.conf', 'kmod/result/hid-magicmouse-palm.ko'): put(str(P/f), (P/f).read_bytes())
        for p, d in closure(['/usr/bin/' + x for x in 'dirname sha256sum cut stat awk tail head find install rm mv rmdir date ls touch'.split()]).items(): put(p, d)
        for x in ('rmmod',): put('/usr/bin/' + x, b'kmod', 0o120777)
        put('/usr/bin/sudo', b'#!/usr/bin/bash\n[ "$1" = -n ] && shift\nexec "$@"\n'); put('/usr/bin/env', Path('/usr/bin/env').resolve().read_bytes())
        put('/t/script', Path(o.script).read_bytes())
    init = INIT.replace('/t/guest\n', 'TAP=1 /t/guest\n') if o.tap else INIT.replace('/t/guest\n', f'cd {HERE.parent}; bash /t/script\n') if o.script else INIT
    put('/init', init.encode())
    dirs = {'dev', 'proc', 'sys', 'run', 'tmp', 'etc'}
    for f in files:
        for d in Path(f).parents: dirs.add(str(d))
    dirs.discard('.')
    links = [('lib', 0o120777, b'usr/lib'), ('bin', 0o120777, b'usr/bin')]
    (OUT/f'{o.name}.cpio').write_bytes(cpio([(d, 0o40755, b'') for d in sorted(dirs)] + links + [(n, m, d) for n, (m, d) in sorted(files.items())]))

    machine = ['-M', 'virt,gic-version=3', '-cpu', 'max,pauth-impdef=on', '-smp', '1', '-m', '1536']
    m2 = machine.copy(); m2[1] += f',dumpdtb={OUT}/{o.name}.virt.dtb'
    sp.run([str(QEMU), *m2, '-display', 'none', '-nodefaults', '-net', 'none'], check=True, stdout=sp.DEVNULL, stderr=sp.PIPE, timeout=30)
    env = {'PATH': '/usr/bin', 'LD_LIBRARY_PATH': str(LIB)}
    dts = run(DTC, '-q', '-I', 'dtb', '-O', 'dts', OUT/f'{o.name}.virt.dtb', env=env).decode()
    assert dts.count('compatible = "linux,dummy-virt";') == 1
    dts = dts.replace('compatible = "linux,dummy-virt";', f'compatible = "{o.board}", "linux,dummy-virt";')
    dts += '\n/ { fake { compatible = "eyelinux,fake-mtp"; multi-touch { apple,power-method = <2>; firmware-name = "apple/tpmtfw-j716c.bin"; %s }; keyboard { }; }; };\n' % o.dt
    run(DTC, '-q', '-I', 'dts', '-O', 'dtb', '-o', OUT/f'{o.name}.dtb', '-', env=env, input=dts.encode())
    cmd = ['nice', '-n', '10', 'bwrap', '--unshare-all', '--die-with-parent', '--new-session', '--cap-drop', 'ALL',
           '--ro-bind', '/usr', '/usr', '--symlink', 'usr/lib', '/lib', '--dev', '/dev', '--proc', '/proc', '--tmpfs', '/tmp', '--clearenv',
           '--ro-bind', QEMU, '/vm', '--ro-bind', MODS/'vmlinuz', '/Image', '--ro-bind', OUT/f'{o.name}.cpio', '/initrd',
           '--ro-bind', OUT/f'{o.name}.dtb', '/dtb', '--', '/vm', *machine, '-accel', 'tcg,thread=single', '-icount', 'shift=1,sleep=off',
           '-nodefaults', '-no-user-config', '-net', 'none', '-display', 'none', '-monitor', 'none', '-no-reboot', '-serial', 'stdio',
           '-kernel', '/Image', '-initrd', '/initrd', '-dtb', '/dtb',
           '-append', 'console=ttyAMA0 rdinit=/init loglevel=4 panic=1 nokaslr slab_debug=FZPU']
    try: r = sp.run([str(c) for c in cmd], stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=225); log, rc = r.stdout, r.returncode
    except sp.TimeoutExpired as e: log, rc = e.stdout or b'', 'timeout'
    text = log.decode(errors='replace').replace('\r', '')
    (OUT/f'{o.name}.log').write_text(text)
    for x in ('.cpio', '.dtb', '.virt.dtb'): (OUT/f'{o.name}{x}').unlink()
    print(o.name, 'exit', rc, *[l for l in text.splitlines() if l.startswith(('T release', 'T bound', 'T abs', 'T keyboard', 'T end', 'T done', 'K ', 'C '))], sep='\n  ')

main()
