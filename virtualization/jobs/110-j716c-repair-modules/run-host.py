#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check the repair start in the network-isolated ARM64 build VM, with a FAT EFI disk and the VM's journal.

    run-host.py <new run name: j716c-repair-vm-*>

Inputs, each checked against its pin: job 104's kit v9 root (read-only share), repair.sh, v9's SSD
initramfs (from the owner's Dec 6 EFI partition copy) and the repair initramfs made from it, copied
into the job, which stays under build/. The EFI disk is a new blank 512 MiB file.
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
OWNER = 'ilinux-j716c-repair-110'
ROOT_RUN = BUILD / 'j716c-v9-speaker-root-v4/job/out'
TOOL = ROOT / 'tools/usb1-omarchy/ssd/repair-modules/repair.sh'
V9_INITRAMFS = (BUILD / 'm5-efi-copy-20261206-162359/aurora/v9/initramfs.cpio.gz',
                '700e3870c0de71fa43188aab142c2b4442a2791f2104885f97eef585394400be')
REPAIR_INITRAMFS = (BUILD / 'repair-modules/repair-initramfs.cpio.gz',
                    '89c5ec95d4d9a6a25877101ffdee4b1f0939c8be0b01c8d94e03208267c0fe93')


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def lock(repo, name, action):
    cmd = ['/bin/bash', str(repo / 'tools/lock.sh'), action, name, OWNER]
    if action == 'acquire':
        cmd += ['J716c repair-start check in the offline VM', '30']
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
    if not args.run_name.startswith('j716c-repair-vm-') or not all(c.isascii() and (c.isalnum() or c == '-') for c in args.run_name):
        parser.error('expected a fresh j716c-repair-vm-* run name')
    if (ROOT_RUN / 'exit.txt').read_text().strip() != '0':
        raise RuntimeError('the root run did not pass')
    digest = (ROOT_RUN / 'ram-root.sha256').read_text().split()[0]
    if not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise RuntimeError('unexpected root digest record')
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
        job.mkdir(mode=0o700)
        shutil.copyfile(HERE / 'run.sh', job / 'run.sh')
        (job / 'run.sh').chmod(0o755)
        shutil.copyfile(TOOL, job / 'repair.sh')
        for (source, pin), name in ((V9_INITRAMFS, 'v9-initramfs.cpio.gz'), (REPAIR_INITRAMFS, 'repair-initramfs.cpio.gz')):
            if sha256(source) != pin:
                raise RuntimeError(f'{name} is not the pinned file')
            shutil.copyfile(source, job / name)
        (job / 'artifacts.sha256').write_text(f'{digest}  /mnt/v9root/omarchy-v9.cpio.zst\n')
        esp = out / 'esp.img'
        with esp.open('xb') as disk:
            disk.truncate(512 << 20)
        command = ['/usr/bin/caffeinate', '-i', str(VM / 'bin/vzrun'), '--cpus', '8',
                   '--mem', '48', '--no-net', '--kernel', str(VM / 'images/alarm/Image-7.1.6-vzrun2-pkg'),
                   '--cmdline', 'console=hvc0 root=/dev/vda rootflags=subvol=@ rw rootwait quiet loglevel=3',
                   '--disk', str(VM / 'images/alarm/root-btrfs.img'), '--disk', str(esp),
                   '--share', f'{job}:job', '--share', f'{ROOT_RUN}:v9root:ro']
        vm_exit = launch(command, out / 'console.log', 1500)
        guest = job / 'out/exit.txt'
        guest_exit = guest.read_text().strip() if guest.is_file() else 'UNKNOWN'
        print(f'VM exit {vm_exit}, repair check exit {guest_exit}')
        return 0 if vm_exit == 0 and guest_exit == '0' else 1


if __name__ == '__main__':
    raise SystemExit(main())
