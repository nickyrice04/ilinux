#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run apply-v10 in the network-isolated ARM64 build VM, inside the kit v9 root, with a FAT EFI disk.

    run-host.py <new run name: j716c-v10-prepare-vm-*>

Inputs, each checked against its pin before the VM starts: job 104's kit v9 root (read-only share),
the linux-aurora -58 package, our two Aura b20 Stage 2 builds, kit v8's b19 Stage 2 and the tools
(copied into the job, which stays under build/). The EFI disk is a new blank 512 MiB file there.
"""

import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
from contextlib import ExitStack


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SIBLING = ROOT.parent / 'apple-silicon-linux-research'
VM = SIBLING / 'virtualization'
BUILD = ROOT / 'build'
OWNER = 'ilinux-j716c-v10-108'
ROOT_RUN = BUILD / 'j716c-v9-speaker-root-v4/job/out'
UPDATE = ROOT / 'tools/usb1-omarchy/ssd/update-v10'
INPUTS = {  # name in job/in -> (source, sha256)
    'linux-aurora-7.3.0.aurora1-58-aarch64.pkg.tar.xz': (
        BUILD / 'v10-inputs/alarm-aurora-testing-20261210.1/linux-aurora-7.3.0.aurora1-58-aarch64.pkg.tar.xz',
        'e3032a3b4e3da5fd3c04e7428a4bc63b9f57670220cf767a3212e6316f3591d9'),
    'aura-b20-v10.bin': (BUILD / 'j716c-inline-candidate-v10-stage2-v1/job/out/v10-v10-stage2.bin',
                         'e214d29d55785954776fa59843502c88261259d1843768a28000d5f59cfa5b99'),
    'aura-b20-v10-log.bin': (BUILD / 'j716c-inline-candidate-v10-stage2-v1/job/out/v10-v10-log-stage2.bin',
                             '9212c5b3e78e7d9ce3899f69226fdf30e03cc8818155b4746ce7e9a18adc2f58'),
    'v9-stage2-base.bin': (BUILD / 'j716c-inline-candidate-usb1-v8-v2/job/out/usb1-v8-v8-stage2.bin',
                           '17a03caf6d8f59b25f3fa7fd36e36e8a83abe63f4fac7e6a4d3717904995903e'),
}
TOOLS = {'make_tree.py': UPDATE / 'make_tree.py',
         'fdt_read.py': ROOT / 'virtualization/jobs/096-j716c-community-kernel/fdt_read.py',
         'ilinux-ssd-install': ROOT / 'tools/usb1-omarchy/ssd/ilinux-ssd-install'}


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def lock(repo, name, action):
    cmd = ['/bin/bash', str(repo / 'tools/lock.sh'), action, name, OWNER]
    if action == 'acquire':
        cmd += ['J716c v10 prepare run in the offline VM', '40']
    subprocess.run(cmd, check=True)


def launch(command, log, timeout):
    with log.open('xb') as stream:
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                                 start_new_session=True)
        try:
            return child.wait(timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            os.killpg(child.pid, signal.SIGINT)
            try:
                child.wait(15)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('run_name', help='New directory name below build')
    args = parser.parse_args()
    if not args.run_name.startswith('j716c-v10-prepare-vm-') or not all(c.isascii() and (c.isalnum() or c == '-') for c in args.run_name):
        parser.error('expected a fresh j716c-v10-prepare-vm-* run name')
    if (ROOT_RUN / 'exit.txt').read_text().strip() != '0':
        raise RuntimeError('the root run did not pass')
    digest = (ROOT_RUN / 'ram-root.sha256').read_text().split()[0]
    if not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise RuntimeError('unexpected root digest record')
    for name, (source, pin) in INPUTS.items():
        if sha256(source) != pin:
            raise RuntimeError(f'{name} is not the pinned input')
    out = BUILD / args.run_name
    with ExitStack() as stack:
        for repo in (ROOT, SIBLING):
            for name in ('quiet', 'vm'):
                lock(repo, name, 'acquire')
                stack.callback(lock, repo, name, 'release')
        if subprocess.run(['/usr/bin/pgrep', '-x', 'vzrun'], stdout=subprocess.DEVNULL).returncode != 1:
            raise RuntimeError('VM already running or process check failed')
        out.mkdir(mode=0o700)
        job = out / 'job'
        (job / 'in').mkdir(mode=0o700, parents=True)
        (job / 'tools').mkdir(mode=0o700)
        for name in ('run.sh', 'harness.py'):
            shutil.copyfile(HERE / name, job / name)
        (job / 'run.sh').chmod(0o755)
        shutil.copyfile(UPDATE / 'apply-v10', job / 'apply-v10')
        for name, source in TOOLS.items():
            shutil.copyfile(source, job / 'tools' / name)
        lines = [f'{digest}  /mnt/v9root/omarchy-v9.cpio.zst']
        for name, (source, pin) in INPUTS.items():
            shutil.copyfile(source, job / 'in' / name)
            lines.append(f'{pin}  /mnt/job/in/{name}')
        (job / 'artifacts.sha256').write_text('\n'.join(lines) + '\n')
        esp = out / 'esp.img'
        with esp.open('xb') as disk:
            disk.truncate(512 << 20)
        command = ['/usr/bin/caffeinate', '-i', str(VM / 'bin/vzrun'), '--cpus', '8',
                   '--mem', '48', '--no-net', '--kernel', str(VM / 'images/alarm/Image-7.1.6-vzrun2-pkg'),
                   '--cmdline', 'console=hvc0 root=/dev/vda rootflags=subvol=@ rw rootwait quiet loglevel=3',
                   '--disk', str(VM / 'images/alarm/root-btrfs.img'), '--disk', str(esp),
                   '--share', f'{job}:job', '--share', f'{ROOT_RUN}:v9root:ro']
        vm_exit = launch(command, out / 'console.log', 2400)
        guest = job / 'out/exit.txt'
        guest_exit = guest.read_text().strip() if guest.is_file() else 'UNKNOWN'
        print(f'VM exit {vm_exit}, v10 prepare run exit {guest_exit}')
        return 0 if vm_exit == 0 and guest_exit == '0' else 1


if __name__ == '__main__':
    raise SystemExit(main())
