#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the speaker preflight (preflight.sh) in the ARM64 build VM.

    run-preflight-host.py <root run> <new preflight run> [--bundle-from <earlier preflight run>]

<root run> is a passed job 104 run under build/ (its omarchy-v9.cpio.zst is the root the
preflight runs from). The stand-in values come from build/j716c-v9-speaker-preflight-inputs
(make_preflight_adt.py), the device tree from the kit's own transform.

Without --bundle-from the guest reaches the network, unlike every other job here: the collector
reads Apple's pinned restore image by HTTPS ranges, about 26 MB. With --bundle-from the bundle
that run kept is used again and the network stays off.
"""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
from contextlib import ExitStack


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SIBLING = ROOT.parent / 'apple-silicon-linux-research'
VM = SIBLING / 'virtualization'
BUILD = ROOT / 'build'
OWNER = 'ilinux-j716c-v9-speaker-preflight104'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def kit_tree():
    """The device tree kit v9 boots with, and its digest."""
    desktop_dt = load('usb1_omarchy_desktop_dt', ROOT / 'tools/usb1-omarchy/desktop_dt.py')
    reference = desktop_dt.V8_REFERENCE.read_bytes()
    if hashlib.sha256(reference).hexdigest() != desktop_dt.V8_REFERENCE_SHA256:
        raise RuntimeError('pinned reference tree changed')
    tree, report = desktop_dt.transform_v9(reference)
    return tree, report['sha256']


def kit_file(relative):
    """One of the kit's own files: in the add-on overlay, or beside the staged test's tests until
    it is registered there."""
    for base in ('tools/usb1-omarchy/overlay-root', 'tools/usb1-omarchy/speaker/overlay-root'):
        if (ROOT / base / relative).is_file():
            return ROOT / base / relative
    raise RuntimeError(f'missing kit file: {relative}')


def lock(repo, name, action):
    cmd = ['/bin/bash', str(repo / 'tools/lock.sh'), action, name, OWNER]
    if action == 'acquire':
        cmd += ['J716c v9 speaker preflight', '60']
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


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('root_run', help='A passed j716c-v9-speaker-root-* run below build')
    parser.add_argument('run_name', help='New directory name below build')
    parser.add_argument('--bundle-from', help='An earlier j716c-v9-speaker-preflight-* run whose bundle is used again')
    args = parser.parse_args()
    names = [args.root_run, args.run_name] + ([args.bundle_from] if args.bundle_from else [])
    if not args.root_run.startswith('j716c-v9-speaker-root-') or \
            not all(name.startswith('j716c-v9-speaker-preflight-') for name in names[1:]) or \
            not all(c.isascii() and (c.isalnum() or c == '-') for name in names for c in name):
        parser.error('expected a j716c-v9-speaker-root-* run and j716c-v9-speaker-preflight-* names')
    root_out = BUILD / args.root_run / 'job/out'
    if (root_out / 'exit.txt').read_text().strip() != '0':
        raise RuntimeError('the root run did not pass')
    digest = (root_out / 'ram-root.sha256').read_text().split()[0]
    if not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise RuntimeError('unexpected root digest record')
    pins = [f'{digest}  /mnt/v9root/omarchy-v9.cpio.zst']
    inputs = {'v9root': root_out, 'pre': BUILD / 'j716c-v9-speaker-preflight-inputs'}
    if args.bundle_from:
        kept = BUILD / args.bundle_from / 'job/out'
        if (kept / 'collect-exit.txt').read_text().strip() != '0':
            raise RuntimeError('that run did not collect a bundle')
        pins.append(f"{sha256_file(kept / 'bundle.PRIVATE.tar')}  /mnt/bundle/bundle.PRIVATE.tar")
        inputs['bundle'] = kept
    stand_in = load('make_preflight_adt', HERE / 'make_preflight_adt.py').STAND_IN_SERIAL
    tree, tree_sha256 = kit_tree()
    out = BUILD / args.run_name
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
        shutil.copyfile(HERE / 'preflight.sh', job / 'run.sh')
        (job / 'run.sh').chmod(0o755)
        (job / 'artifacts.sha256').write_text('\n'.join(pins) + '\n')
        (job / 'mode').write_text('reuse\n' if args.bundle_from else 'collect\n')
        (job / 'kit-tree.dtb').write_bytes(tree)
        # As the boot loader writes it into the tree it hands to Linux: the string and its end.
        (job / 'dt-serial-number').write_bytes(stand_in + b'\0')
        for name, relative in (('kit-wireplumber-rules.conf', 'etc/wireplumber/wireplumber.conf.d/59-ilinux-speakers-locked.conf'),
                               ('kit-tmpfiles.conf', 'etc/tmpfiles.d/ilinux-speakers-locked.conf'),
                               ('ilinux-speaker-test', 'usr/local/bin/ilinux-speaker-test')):
            shutil.copyfile(kit_file(relative), job / name)
        (job / 'inputs.json').write_text(json.dumps({
            'root_run': args.root_run, 'root_sha256': digest, 'bundle_from': args.bundle_from,
            'kit_tree_sha256': tree_sha256, 'kit_tree_bytes': len(tree)}, indent=1) + '\n')
        # Only the collecting run uses the VM's NAT.
        network = ['--no-net'] if args.bundle_from else []
        command = ['/usr/bin/caffeinate', '-i', str(VM / 'bin/vzrun'), '--cpus', '8',
                   '--mem', '48', *network, '--kernel', str(VM / 'images/alarm/Image-7.1.6-vzrun2-pkg'),
                   '--cmdline', 'console=hvc0 root=/dev/vda rootflags=subvol=@ rw rootwait quiet loglevel=3',
                   '--disk', str(VM / 'images/alarm/root-btrfs.img'), '--share', f'{job}:job']
        for tag, path in inputs.items():
            if not path.is_dir() or path.is_symlink():
                raise RuntimeError(f'Missing input share: {tag}')
            command += ['--share', f'{path}:{tag}:ro']
        vm_exit = launch(command, out / 'console.log', 2400)
        guest = job / 'out/exit.txt'
        guest_exit = guest.read_text().strip() if guest.is_file() else 'UNKNOWN'
        print(f'VM exit {vm_exit}, speaker preflight exit {guest_exit}')
        return 0 if vm_exit == 0 and guest_exit == '0' else 1


if __name__ == '__main__':
    raise SystemExit(main())
