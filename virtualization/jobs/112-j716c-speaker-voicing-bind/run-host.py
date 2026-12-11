#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the ilinux-speaker-voicing mechanism check (voicing_bind_check.py) in the network-isolated ARM64 build VM.

    run-host.py <new run name: j716c-voicing-bind-vm-*>

Inputs: job 104's kit v9 root (read-only share), the tool, the profile tool and the check (copied
into the job), and the wiring record of speaker preflight run v6 (private, copied into the job,
which stays under build/).
"""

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
OWNER = 'ilinux-j716c-voicing-bind112'
ROOT_RUN = BUILD / 'j716c-v9-speaker-root-v4/job/out'
WIRING = BUILD / 'j716c-v9-speaker-preflight-v6/job/out/wiring.json'
TOOL = ROOT / 'tools/usb1-omarchy/speaker/voicing/make_voicing_profile.py'
VOICING = ROOT / 'tools/usb1-omarchy/speaker/voicing/ilinux-speaker-voicing'


def lock(repo, name, action):
    cmd = ['/bin/bash', str(repo / 'tools/lock.sh'), action, name, OWNER]
    if action == 'acquire':
        cmd += ['J716c speaker voicing bind check in the offline VM', '60']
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
    if not args.run_name.startswith('j716c-voicing-bind-vm-') or not all(c.isascii() and (c.isalnum() or c == '-') for c in args.run_name):
        parser.error('expected a fresh j716c-voicing-bind-vm-* run name')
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
        shutil.copyfile(HERE / 'voicing_bind_check.py', job / 'voicing_bind_check.py')
        shutil.copyfile(TOOL, job / 'make_voicing_profile.py')
        shutil.copyfile(VOICING, job / 'ilinux-speaker-voicing')
        shutil.copyfile(WIRING, job / 'wiring.json')
        (job / 'artifacts.sha256').write_text(f'{digest}  /mnt/v9root/omarchy-v9.cpio.zst\n')
        command = ['/usr/bin/caffeinate', '-i', str(VM / 'bin/vzrun'), '--cpus', '8',
                   '--mem', '48', '--no-net', '--kernel', str(VM / 'images/alarm/Image-7.1.6-vzrun2-pkg'),
                   '--cmdline', 'console=hvc0 root=/dev/vda rootflags=subvol=@ rw rootwait quiet loglevel=3',
                   '--disk', str(VM / 'images/alarm/root-btrfs.img'), '--share', f'{job}:job',
                   '--share', f'{ROOT_RUN}:v9root:ro']
        vm_exit = launch(command, out / 'console.log', 1800)
        guest = job / 'out/exit.txt'
        guest_exit = guest.read_text().strip() if guest.is_file() else 'UNKNOWN'
        print(f'VM exit {vm_exit}, speaker voicing bind checks exit {guest_exit}')
        return 0 if vm_exit == 0 and guest_exit == '0' else 1


if __name__ == '__main__':
    raise SystemExit(main())
