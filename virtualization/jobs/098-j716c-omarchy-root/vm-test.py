#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Boot the packaged root and exact Image on virtual hardware without disks."""

import argparse
from contextlib import ExitStack
import hashlib
import importlib.util
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('job098_host', HERE / 'run-host.py')
host = importlib.util.module_from_spec(spec)
spec.loader.exec_module(host)
BUILD, ROOT, SIBLING, VM = host.BUILD, host.ROOT, host.SIBLING, host.VM
launch, lock = host.launch, host.lock


IMAGE = BUILD / 'j716c-community-kernel/build-v4/job/out/Image'
IMAGE_SHA = '623256d6cb8eeaf9c718a382a2bce59de7ab0b3ffb7c2d399cffc4a979292eae'
MARKER = 'ILINUX31AZ_VZ_SMOKE_PASS'


def file_hash(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def write_probe_archive(stream):
    """Append a test-only systemd unit to an unmodified compressed root."""
    def entry(name, payload, index, mode):
        path = name.encode('ascii') + b'\0'
        fields = (index, mode, 0, 0, 1, 0, len(payload), 0, 0, 0, 0, len(path), 0)
        header = b'070701' + ''.join(f'{field:08x}' for field in fields).encode('ascii') + path
        stream.write(header + bytes(-len(header) % 4))
        stream.write(payload + bytes(-len(payload) % 4))

    stream.write(bytes(-stream.tell() % 4))
    entry('usr/local/lib/ilinux-j716c/vm-smoke.sh', (HERE / 'vm-smoke.sh').read_bytes(), 1, 0o100755)
    unit = b'''[Unit]
Description=J716c lab root VM smoke test
ConditionKernelCommandLine=ilinux.vm_smoke=1

[Service]
Type=oneshot
ExecStart=/usr/local/lib/ilinux-j716c/vm-smoke.sh
StandardOutput=journal+console
StandardError=journal+console
TimeoutStartSec=50s
'''
    entry('etc/systemd/system/ilinux-vm-smoke.service', unit, 2, 0o100644)
    target = b'''[Unit]
Description=J716c isolated VM test
Requires=ilinux-vm-smoke.service
After=ilinux-vm-smoke.service
'''
    entry('etc/systemd/system/ilinux-vm-smoke.target', target, 3, 0o100644)
    entry('TRAILER!!!', b'', 0, 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('assembly_run', help='Successful j716c-31az-* assembly directory basename')
    args = parser.parse_args()
    name = args.assembly_run
    if not name.startswith('j716c-31az-') or not all(
            c.isascii() and (c.isalnum() or c == '-') for c in name):
        parser.error('expected j716c-31az-* assembly directory basename')
    base = BUILD / name / 'job/out'
    image = base / 'omarchy-31az.cpio.zst'
    expected = (base / 'ram-root.sha256').read_text().split()[0]
    if (base / 'exit.txt').read_text().strip() != '0':
        raise RuntimeError('Guest assembly did not pass')
    if file_hash(image) != expected or file_hash(IMAGE) != IMAGE_SHA:
        raise RuntimeError('Kernel or RAM root hash differs')
    with ExitStack() as stack:
        for repo in (ROOT, SIBLING):
            for key in ('quiet', 'vm'):
                lock(repo, key, 'acquire')
                stack.callback(lock, repo, key, 'release')
        if subprocess.run(['/usr/bin/pgrep', '-x', 'vzrun'],
                          stdout=subprocess.DEVNULL).returncode != 1:
            raise RuntimeError('VM already running or process check failed')
        out = Path(tempfile.mkdtemp(prefix='vm-smoke-', dir=base.parent.parent))
        print(f'VM smoke run: {out.name}', flush=True)
        initrd = out / 'test-root.cpio.zst'
        # APFS cloning avoids another physical copy. It also keeps the assembly
        # artifact untouched when appending the test unit.
        if subprocess.run(['/bin/cp', '-c', str(image), str(initrd)]).returncode:
            shutil.copyfile(image, initrd)
        with initrd.open('ab') as stream:
            write_probe_archive(stream)
        try:
            command = ['/usr/bin/caffeinate', '-i', str(VM / 'bin/vzrun'), '--cpus', '8',
                       '--mem', '32', '--no-net', '--kernel', str(IMAGE), '--initrd', str(initrd),
                       '--cmdline', 'console=hvc0 rdinit=/init rw systemd.unit=ilinux-vm-smoke.target '
                       'ilinux.vm_smoke=1 systemd.show_status=1 panic=20']
            code = launch(command, out / 'console.log', 180)
        finally:
            initrd.unlink()
        lines = (out / 'console.log').read_text(errors='replace').splitlines()
        passed = code == 0 and any(MARKER in line for line in lines)
        print(f'VM exit {code}, matched kernel and root smoke {"PASS" if passed else "FAILED"}')
        return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
