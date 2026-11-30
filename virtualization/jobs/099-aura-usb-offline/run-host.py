#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run pinned Aura tests in the retained VM without a real USB connection."""
import argparse
from contextlib import ExitStack
import importlib.util
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    'job098_host', HERE.parent / '098-j716c-omarchy-root/run-host.py')
host = importlib.util.module_from_spec(spec)
spec.loader.exec_module(host)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('run_number', type=int)
    run_number = args.parse_args().run_number
    if not 1 <= run_number <= 99:
        args.error('choose an unused run number between 1 and 99')
    out = host.BUILD / f'j716c-aura-offline-v{run_number}'
    shares = {
        'aura-source': host.BUILD / 'community31ay-inputs',
        'aura-build': host.BUILD / 'j716c-community-graphics/build-v1/job/out/aura',
        'test-wheels': host.BUILD / 'j716c-aura-transport-inputs',
    }
    with ExitStack() as stack:
        for repo in (host.ROOT, host.SIBLING):
            for name in ('quiet', 'vm'):
                host.lock(repo, name, 'acquire')
                stack.callback(host.lock, repo, name, 'release')
        if subprocess.run(['/usr/bin/pgrep', '-x', 'vzrun'],
                          stdout=subprocess.DEVNULL).returncode != 1:
            raise RuntimeError('VM already running or process check failed')
        out.mkdir(mode=0o700)
        job = out / 'job'
        job.mkdir(mode=0o700)
        for name in ('run.sh', 'inputs.sha256', 'test_retained_aura.py'):
            shutil.copyfile(HERE / name, job / name)
        (job / 'run.sh').chmod(0o700)
        vm = host.VM
        command = ['/usr/bin/caffeinate', '-i', str(vm / 'bin/vzrun'), '--cpus', '4',
                   '--mem', '8', '--no-net', '--kernel', str(vm / 'images/alarm/Image-7.1.6-vzrun2-pkg'),
                   '--cmdline', 'console=hvc0 root=/dev/vda rootflags=subvol=@ rw rootwait quiet loglevel=3',
                   '--disk', str(vm / 'images/alarm/root-btrfs.img'), '--share', f'{job}:job']
        for tag, path in shares.items():
            if not path.is_dir() or path.is_symlink():
                raise RuntimeError(f'Missing input share: {tag}')
            command += ['--share', f'{path}:{tag}:ro']
        vm_exit = host.launch(command, out / 'console.log', 360)
        guest = job / 'out/exit.txt'
        guest_exit = guest.read_text().strip() if guest.is_file() else 'UNKNOWN'
        print(f'VM exit {vm_exit}, Aura tests exit {guest_exit}')
        return 0 if vm_exit == 0 and guest_exit == '0' else 1


if __name__ == '__main__':
    raise SystemExit(main())
