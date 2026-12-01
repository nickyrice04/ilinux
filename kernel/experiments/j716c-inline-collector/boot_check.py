#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the newly built collector and exact matched Image in a diskless ARM64 VM."""

import argparse
from contextlib import ExitStack
import importlib.util
import json
import os
from pathlib import Path
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', type=Path, help='Completed collector build job/out directory')
    args = parser.parse_args()
    directory = args.build.resolve(strict=True)
    if (ROOT / 'build').resolve(strict=True) not in directory.parents:
        parser.error('Expected collector output under the project build directory')
    out = directory.parent.parent
    build_receipt = json.loads((directory / 'receipt.json').read_text())
    if build_receipt['marker'] != 'J716C-26B131-RAM1':
        raise ValueError('Unexpected collector marker')

    host = load('j716c_collector_boot_vm', 'virtualization/jobs/098-j716c-omarchy-root/run-host.py')
    verify = load('j716c_collector_boot_inputs', 'tools/j716c-ram-diagnostic-offline/verify.py')
    observe = load('j716c_collector_boot_receipt', 'virtualization/jobs/095-direct31ah-kernel/check_vm.py')
    manifest, _ = verify.manifests()
    kernel = manifest['components']['kernel']
    image = verify.read_role(ROOT, kernel, 'Image')
    initrd = verify.read_pinned(ROOT, str((directory / 'initramfs.cpio.gz').relative_to(ROOT)),
                               build_receipt['bytes'], build_receipt['sha256'], 'collector initrd')
    verify.inline.initrd_info(initrd)

    owner = f'codex-j716c-collector-boot-{os.getpid()}'
    with ExitStack() as held:
        for repo in (ROOT, host.SIBLING):
            for lock in ('quiet', 'vm'):
                command = ['/bin/bash', str(repo / 'tools/lock.sh')]
                subprocess.run([*command, 'acquire', lock, owner, 'J716c RAM collector diskless boot', '15'],
                               check=True)
                held.callback(subprocess.run, [*command, 'release', lock, owner], check=True)
        process = subprocess.run(['/usr/bin/pgrep', '-x', 'vzrun'], check=False,
                                 stdout=subprocess.DEVNULL)
        if process.returncode != 1:
            raise RuntimeError('VM already running or process check failed')
        staged = out / 'diskless'
        staged.mkdir(mode=0o700)
        image_path = staged / 'Image'
        initrd_path = staged / 'initramfs.cpio.gz'
        image_path.write_bytes(image)
        initrd_path.write_bytes(initrd)
        log = staged / 'console.log'
        command = [
            str(host.VM / 'bin/vzrun'), '--cpus', '4', '--mem', '4', '--no-net',
            '--kernel', str(image_path), '--initrd', str(initrd_path), '--cmdline',
            'console=hvc0 rdinit=/init ilinux-j716c-ram1.vmcontrol=1 quiet loglevel=3',
        ]
        deadline = False
        try:
            host.launch(command, log, 90)
        except subprocess.TimeoutExpired:
            deadline = True

    with log.open('rb') as stream:
        data = stream.read(observe.MAX_INPUT + 1)
    report = observe.inspect(data)
    lines = {line.strip() for line in data.splitlines()}
    expected = (
        b'J716C-26B131-RAM1    LINUX PID 1 STARTED',
        b'J716C-26B131-RAM1    COLLECTION COMPLETE',
        b'GENERIC ARM64 VM CONTROL',
        b'CPUs online 4    workers passed 4',
        b'Worker check PASS    Worker timers PASS',
        b'64 MiB RAM checksum PASS',
        b'OS loader UNKNOWN (UNKNOWN)',
        b'Onboard ANS DT UNKNOWN',
        b'Waiting for operator return',
    )
    visible = all(token in lines for token in expected)
    if not visible:
        report['errors'].append('VISIBLE_SUMMARY_INCOMPLETE')
    if not deadline:
        report['errors'].append('EXIT_BEFORE_HOST_BOUND')
    if report['errors']:
        report['status'] = 'FAIL'
    report.update({
        'Image_sha256': verify.inline.digest(image),
        'initramfs_sha256': build_receipt['sha256'],
        'visible_summaries_passed': visible,
        'firmware_identity_tested': False,
        'physical_storage_tested': False,
        'native_display_tested': False,
        'disk_attached': False,
        'nic_attached': False,
        'share_attached': False,
        'stopped_at_90_second_host_bound': deadline,
        'native_ready': False,
        'restart_ready': False,
    })
    output = json.dumps(report, indent=2, sort_keys=True) + '\n'
    (staged / 'receipt.json').write_text(output)
    print(output, end='')
    return report['status'] != 'PASS'


if __name__ == '__main__':
    raise SystemExit(main())
