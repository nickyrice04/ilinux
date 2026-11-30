#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run only the exact retained Image and collector on generic diskless VZ."""
import argparse
from contextlib import ExitStack
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('j716c_ram_diagnostic_verify', HERE / 'verify.py')
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
ROOT = verify.ROOT
host = verify.load('j716c_diagnostic_vz_host', 'virtualization/jobs/098-j716c-omarchy-root/run-host.py')
receipt = verify.load('j716c_diagnostic_vz_receipt', 'virtualization/jobs/095-direct31ah-kernel/check_vm.py')
OWNER = 'codex-j716c-ram-diagnostic'


def lock(repo, name, action):
    command = ['/bin/bash', str(repo / 'tools/lock.sh'), action, name, OWNER]
    if action == 'acquire':
        command += ['Diskless J716c Image and PID1 VM control', '15']
    subprocess.run(command, check=True)


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    expected = verify.verify(ROOT)
    manifest, package = verify.manifests()
    image = verify.read_role(ROOT, manifest['components']['kernel'], 'Image')
    initrd = verify.read_initrd(ROOT, package)
    with ExitStack() as held:
        for repo in (ROOT, host.SIBLING):
            for name in ('quiet', 'vm'):
                lock(repo, name, 'acquire')
                held.callback(lock, repo, name, 'release')
        if subprocess.run(['/usr/bin/pgrep', '-x', 'vzrun'],
                          stdout=subprocess.DEVNULL).returncode != 1:
            raise RuntimeError('VM already running or process check failed')
        out = Path(tempfile.mkdtemp(prefix='j716c-ram-diagnostic-vm-', dir=ROOT / 'build'))
        print(f'Private VM evidence directory: {out.name}', flush=True)
        stopped_at_host_bound = False
        vm_exit = None
        with tempfile.TemporaryDirectory(prefix='vm-input-', dir=out) as staged:
            image_path = Path(staged) / 'Image'
            initrd_path = Path(staged) / 'initramfs.cpio.gz'
            image_path.write_bytes(image)
            initrd_path.write_bytes(initrd)
            command = [str(host.VM / 'bin/vzrun'), '--cpus', '4', '--mem', '4', '--no-net',
                       '--kernel', str(image_path), '--initrd', str(initrd_path), '--cmdline',
                       'console=hvc0 rdinit=/init ilinux31ah.vmcontrol=1 quiet loglevel=3']
            try:
                vm_exit = host.launch(command, out / 'console.log', 90)
            except subprocess.TimeoutExpired:
                stopped_at_host_bound = True
        with (out / 'console.log').open('rb') as stream:
            report = receipt.inspect(stream.read(receipt.MAX_INPUT + 1))
        report.update({'Image_sha256': expected['Image']['sha256'],
                       'initramfs_sha256': expected['initramfs']['sha256'],
                       'disk_attached': False, 'nic_attached': False, 'share_attached': False,
                       'vm_exit_before_bound': vm_exit, 'stopped_at_90_second_host_bound': stopped_at_host_bound,
                       'native_ready': False, 'restart_ready': False})
        if not stopped_at_host_bound:
            report['status'] = 'FAIL'
            report['errors'].append('EXIT_BEFORE_HOST_BOUND')
        text = json.dumps(report, indent=2, sort_keys=True) + '\n'
        (out / 'receipt.json').write_text(text)
        print(text, end='')
        return report['status'] != 'PASS'


if __name__ == '__main__':
    raise SystemExit(main())
