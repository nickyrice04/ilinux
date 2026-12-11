#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the Touch ID kit checks in the retained network-isolated ARM64 build VM."""

import argparse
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
OWNER = 'ilinux-j716c-touchid105'
KIT = ROOT / 'tools/usb1-omarchy/ssd/touchid/apply-touchid'


def lock(repo, name, action):
    cmd = ['/bin/bash', str(repo / 'tools/lock.sh'), action, name, OWNER]
    if action == 'acquire':
        cmd += ['J716c Touch ID kit checks in the offline VM', '60']
    subprocess.run(cmd, check=True)


def launch(command, log, timeout):
    with log.open('xb') as stream:
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                 stdout=stream, stderr=subprocess.STDOUT,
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


def kit_paths():
    """The repository files apply-touchid installs, as its FILES list names them."""
    text = KIT.read_text()
    return [m[1] for m in re.finditer(r'^    "/[^"|]+\|[0-7]{4}\|([^"|]+)\|(?:[0-9a-f]{64}|SELF)"$', text, re.M)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_name', help='New directory name below build')
    args = parser.parse_args()
    if not args.run_name.startswith('j716c-touchid-vm-') or not all(
            c.isascii() and (c.isalnum() or c == '-') for c in args.run_name):
        parser.error('expected a fresh j716c-touchid-vm-* run name')
    out = BUILD / args.run_name
    # The kit v9 root, Aurora's packaging key, and the Touch ID packages. Read-only in the guest.
    inputs = {'gfx': BUILD / 'j716c-31az-inputs',
              'v9root': BUILD / 'j716c-v9-speaker-root-v4/job/out',
              'touchid': BUILD / 'j716c-touchid-inputs',
              'kernel58': BUILD / 'v10-inputs/alarm-aurora-testing-20261210.1'}
    with ExitStack() as stack:
        for repo in (ROOT, SIBLING):
            for name in ('quiet', 'vm'):
                lock(repo, name, 'acquire')
                stack.callback(lock, repo, name, 'release')
        if subprocess.run(['/usr/bin/pgrep', '-x', 'vzrun'],
                          stdout=subprocess.DEVNULL).returncode != 1:
            raise RuntimeError('VM already running or process check failed')
        out.mkdir(mode=0o700)
        job = out / 'job'
        job.mkdir(mode=0o700)
        for file in ('run.sh', 'artifacts.sha256'):
            shutil.copyfile(HERE / file, job / file)
        (job / 'run.sh').chmod(0o755)
        paths = kit_paths()
        if len(paths) != 10:
            raise RuntimeError('unexpected FILES list in apply-touchid')
        for path in paths:
            target = job / 'kit' / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, target)
        command = ['/usr/bin/caffeinate', '-i', str(VM / 'bin/vzrun'), '--cpus', '8',
                   '--mem', '48', '--no-net', '--kernel', str(VM / 'images/alarm/Image-7.1.6-vzrun2-pkg'),
                   '--cmdline', 'console=hvc0 root=/dev/vda rootflags=subvol=@ rw rootwait quiet loglevel=3',
                   '--disk', str(VM / 'images/alarm/root-btrfs.img'), '--share', f'{job}:job']
        for tag, path in inputs.items():
            if not path.is_dir() or path.is_symlink():
                raise RuntimeError(f'Missing input share: {tag}')
            command += ['--share', f'{path}:{tag}:ro']
        vm_exit = launch(command, out / 'console.log', 3600)
        guest = job / 'out/exit.txt'
        guest_exit = guest.read_text().strip() if guest.is_file() else 'UNKNOWN'
        print(f'VM exit {vm_exit}, Touch ID kit checks exit {guest_exit}')
        return 0 if vm_exit == 0 and guest_exit == '0' else 1


if __name__ == '__main__':
    raise SystemExit(main())
