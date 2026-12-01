#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compile and self-test the original RAM collector inside an isolated ARM64 VM."""

import argparse
from contextlib import ExitStack
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OLD = ROOT / 'kernel/experiments/direct31ah/linux'


def run(name):
    spec = importlib.util.spec_from_file_location(
        'j716c_collector_vm', ROOT / 'virtualization/jobs/098-j716c-omarchy-root/run-host.py')
    host = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(host)

    scratch = host.BUILD / name
    owner = f'codex-j716c-collector-{os.getpid()}'
    with ExitStack() as held:
        for repo in (ROOT, host.SIBLING):
            for lock in ('quiet', 'vm'):
                command = ['/bin/bash', str(repo / 'tools/lock.sh')]
                subprocess.run([*command, 'acquire', lock, owner, 'J716c RAM collector build', '15'],
                               check=True)
                held.callback(subprocess.run, [*command, 'release', lock, owner], check=True)
        proc_check = subprocess.run(['/usr/bin/pgrep', '-x', 'vzrun'],
                                    stdout=subprocess.DEVNULL, check=False)
        if proc_check.returncode != 1:
            raise RuntimeError('VM already running or process check failed')

        scratch.mkdir(mode=0o700)
        job = scratch / 'job'
        job.mkdir(mode=0o700)
        for name in ('compose.py', 'evidence.h', 'run.sh'):
            shutil.copyfile(HERE / name, job / name)
        for name in ('diag_init.c', 'make_initramfs.py'):
            shutil.copyfile(OLD / name, job / name)
        (job / 'run.sh').chmod(0o700)
        command = [
            '/usr/bin/caffeinate', '-i', str(host.VM / 'bin/vzrun'),
            '--cpus', '4', '--mem', '4', '--no-net',
            '--kernel', str(host.VM / 'images/alarm/Image-7.1.6-vzrun2-pkg'),
            '--cmdline', 'console=hvc0 root=/dev/vda rootflags=subvol=@ rw rootwait quiet loglevel=3',
            '--disk', str(host.VM / 'images/alarm/root-btrfs.img'),
            '--share', f'{job}:job',
        ]
        exit_code = host.launch(command, scratch / 'console.log', 150)
        out = job / 'out'
        state = out / 'exit.txt'
        if exit_code or not state.is_file() or state.read_text() != '0\n':
            raise RuntimeError(f'Collector build failed. See {scratch.relative_to(ROOT)}/console.log')
        result = json.loads((out / 'initramfs.json').read_text())
        if json.loads((out / 'selftest-evidence.json').read_text()) != {
            'test': 'j716c_evidence', 'result': 'PASS',
        }:
            raise RuntimeError('Missing evidence self-test receipt')
        result.update({
            'scope': 'ISOLATED_ARM64_BUILD_VM',
            'marker': 'J716C-26B131-RAM1',
            'native_ready': False,
            'restart_ready': False,
            'selftests_passed': ['workers', 'worker-timeout', 'evidence'],
        })
        report = json.dumps(result, indent=2, sort_keys=True) + '\n'
        (out / 'receipt.json').write_text(report)
        print(report, end='')
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', help='Fresh build/j716c-inline-collector-* directory name')
    args = parser.parse_args()
    if not re.fullmatch(r'j716c-inline-collector-[a-zA-Z0-9-]+', args.name):
        parser.error('Enter a fresh j716c-inline-collector-* name')
    if sys.platform != 'darwin':
        parser.error('The retained build VM needs a macOS host')
    return run(args.name)


if __name__ == '__main__':
    raise SystemExit(main())
