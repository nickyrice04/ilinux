#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the retained inline parser harness against pinned Aura source in the VM."""

from contextlib import ExitStack
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys


HERE = Path(__file__).resolve().parent
COMMIT = '9da61857f9d9262bd64c023fbc1b18315b12d0af'
IMAGE = '623256d6cb8eeaf9c718a382a2bce59de7ab0b3ffb7c2d399cffc4a979292eae'
INITRD = '06254e6367b1a22f69db7b6edd0b03a8849d1ad9b7ebfb9698b72e88af688a56'
ARCHIVE = 'ead74e8b7f12d90ad64a9fab36dbe91c50720c0f24ea8695c50135759c43f1c9'
ARCHIVE_NAME = f'aura-{COMMIT}.tar.gz'
INITRD_NAME = 'initramfs-direct31ah.cpio.gz'
PIN_CHANGES = {
    'aura-raw.ld': '69fed99a4cc61abb6e2b416c65e53187a136eaaf',
    'src/kboot.c': '15d6b602d9dd9bb4d7231c56c1a047b744f7140c',
    'src/main.c': '866d8b91bae7b1b561d66a130e4416acf0036653',
}
HARNESS = Path('kernel/experiments/direct31ai/transport')
FDT = Path('kernel/experiments/direct31ah/linux')


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def verify(path, digest):
    sha256 = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            sha256.update(chunk)
    if sha256.hexdigest() != digest:
        raise ValueError(f'Input SHA-256 mismatch: {path.name}')


def synthetic_fdt(inline):
    fdt = inline.fdt
    cpus = []
    for index, mpidr in enumerate(inline.dtcheck.EXPECTED):
        cpus.append(fdt.Node(f'cpu@{mpidr:x}', {
            'reg': struct.pack('>Q', mpidr),
            'cpu-release-addr': bytes(8),
            'enable-method': b'spin-table\0',
            'capacity-dmips-mhz': struct.pack('>I', 794 if index < 12 else 1024),
        }))
    root = fdt.Node('', {'compatible': b'apple,j716c\0apple,t6050\0'}, [
        fdt.Node('cpus', children=cpus),
        fdt.Node('chosen'),
    ])
    return fdt.encode(root, [], 0)


def guest():
    if sys.platform != 'linux' or HERE != Path('/mnt/job'):
        raise ValueError('isolated Linux VM required')
    inputs = Path('/mnt/inputs')
    archive = inputs / ARCHIVE_NAME
    image = inputs / 'Image'
    initrd = inputs / INITRD_NAME
    for path, digest in ((archive, ARCHIVE), (image, IMAGE), (initrd, INITRD)):
        verify(path, digest)

    work = Path('/run/ilinux-j716c-inline')
    work.mkdir(mode=0o700)
    subprocess.run(['tar', '-xzf', str(archive), '--no-same-owner',
                    '--no-same-permissions', '-C', str(work)], check=True)
    source = work / f'aura-{COMMIT}'
    harness = work / HARNESS
    shutil.copytree(HERE / HARNESS, harness)
    shutil.copytree(HERE / FDT, work / FDT)
    pins_path = harness / 'source-pins.json'
    pins = json.loads(pins_path.read_text())
    pins['commit'] = COMMIT
    pins['git_blobs'].update(PIN_CHANGES)
    pins_path.write_text(json.dumps(pins, indent=2) + '\n')
    inline = load('j716c_inline_fixture', harness / 'inline.py')
    inline.qualify_source(source)

    dtb = work / 'parser-fixture.dtb'
    payload = work / 'parser-input.bin'
    tree = synthetic_fdt(inline)
    dtb.write_bytes(tree)
    payload.write_bytes(inline.make_payload(image.read_bytes(), tree, initrd.read_bytes()))
    out = work / 'parser-tests'
    subprocess.run([sys.executable, '-I', '-B', str(harness / 'run_public_mock.py'),
                    '--source-tree', str(source), '--payload', str(payload),
                    '--image', str(image), '--dtb', str(dtb), '--initramfs', str(initrd),
                    '--output', str(out)], check=True)
    result = json.loads((out / 'result.json').read_text())
    result.update({'fixture_dtb': 'SYNTHETIC_CPU_TOPOLOGY_ONLY',
                   'actual_stage1_binary_executed': False,
                   'physical_storage_or_usb_exercised': False})
    (HERE / 'out/result.json').write_text(json.dumps(result, indent=2) + '\n')


def host(run_name):
    root = HERE.parents[2]
    runner = load('j716c_inline_vm_host', root / 'virtualization/jobs/098-j716c-omarchy-root/run-host.py')
    vm = runner.VM
    sources = (
        (runner.BUILD / 'community31ay-inputs' / ARCHIVE_NAME, ARCHIVE),
        (runner.BUILD / 'j716c-community-kernel/build-v4/job/out/Image', IMAGE),
        (runner.BUILD / 'direct31ah-kernel/job/out' / INITRD_NAME, INITRD),
    )
    scratch = runner.BUILD / run_name
    owner = f'codex-j716c-inline-{os.getpid()}'
    with ExitStack() as stack:
        for repo in (root, runner.SIBLING):
            for name in ('quiet', 'vm'):
                lock = ['/bin/bash', str(repo / 'tools/lock.sh')]
                subprocess.run([*lock, 'acquire', name, owner, 'J716c inline parser VM', '10'],
                               check=True)
                stack.callback(subprocess.run, [*lock, 'release', name, owner], check=True)
        if subprocess.run(['/usr/bin/pgrep', '-x', 'vzrun'],
                          stdout=subprocess.DEVNULL).returncode != 1:
            raise RuntimeError('VM already running or process check failed')
        scratch.mkdir(mode=0o700)
        job = scratch / 'job'
        job.mkdir(mode=0o700)
        inputs = scratch / 'inputs'
        inputs.mkdir(mode=0o700)
        for source, digest in sources:
            staged = inputs / source.name
            shutil.copyfile(source, staged)
            verify(staged, digest)
        for name in ('run.py', 'run.sh'):
            shutil.copyfile(HERE / name, job / name)
        (job / 'run.sh').chmod(0o700)
        for base, files in ((HARNESS, ('inline.py', 'run_public_mock.py', 'source-pins.json',
                                       'mock_prefix.c', 'mock_suffix.c')),
                            (FDT, ('fdt_read.py', 'check_dtb.py'))):
            (job / base).mkdir(parents=True)
            for name in files:
                shutil.copyfile(root / base / name, job / base / name)
        command = ['/usr/bin/caffeinate', '-i', str(vm / 'bin/vzrun'), '--cpus', '4', '--mem', '8',
                   '--no-net', '--kernel', str(vm / 'images/alarm/Image-7.1.6-vzrun2-pkg'),
                   '--cmdline', 'console=hvc0 root=/dev/vda rootflags=subvol=@ rw rootwait quiet loglevel=3',
                   '--disk', str(vm / 'images/alarm/root-btrfs.img'), '--share', f'{job}:job',
                   '--share', f'{inputs}:inputs:ro']
        exit_code = runner.launch(command, scratch / 'console.log', 180)
        receipt = job / 'out/result.json'
        guest_status = job / 'out/exit.txt'
        if exit_code != 0 or not guest_status.is_file() or guest_status.read_text() != '0\n':
            print(f'Offline VM job failed. See {scratch.relative_to(root)}/console.log.', file=sys.stderr)
            return 1
        if not receipt.is_file():
            print('Offline VM job did not write a receipt.', file=sys.stderr)
            return 1
        print(receipt.relative_to(root))
        return 0


def main():
    if sys.argv[1:] == ['--guest']:
        guest()
        return 0
    if (len(sys.argv) != 2 or not sys.argv[1].startswith('j716c-inline-offline-') or
            not all(c.isascii() and (c.isalnum() or c == '-') for c in sys.argv[1])):
        raise SystemExit('Supply a new j716c-inline-offline-* run name.')
    return host(sys.argv[1])


if __name__ == '__main__':
    raise SystemExit(main())
