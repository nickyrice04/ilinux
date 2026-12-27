#!/usr/bin/python3 -IB
"""Read pinned kernel sources that are already on this disk. Never fetches.

A source is named by (build, path). The build maps to a full commit. The blob id
comes from a local tree object, and the content from whichever local repository
already holds that blob, or from the unpacked build 58 tree if its hash matches.
Lazy fetching and optional locks are off for every git call, and a missing blob
is an error, not a download.

  python3 -IB pins.py BUILD PATH        print a file
  python3 -IB pins.py BUILD PATH --id   print its blob id and where it was read
"""
import hashlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUMMIT = os.path.dirname(os.path.dirname(HERE))
COMMITS = {
    '58': '84734bd09c79f298a478c7483a1ba611621d6964',
    '79': 'eaa4888ea110be7d054c0d8c04de44b90971fc0d',
    '84': '5d87fa79150ac61d161df0f5e2408d04d9a296c8',
}
REPOS = [os.path.join(SUMMIT, p) for p in (
    'kernel/upstream/linux-delta/.git',
    'sleep/upstream/adjacent/git/aurora-silicon-linux.git')]
TREE58 = os.path.join(SUMMIT, 'sleep/upstream/src58/linux')
MAX_BLOB = 8 << 20


class Missing(Exception):
    """The source is not available locally."""


def git_env():
    return {'PATH': '/usr/bin:/bin', 'HOME': '/nonexistent', 'LC_ALL': 'C',
            'GIT_NO_LAZY_FETCH': '1', 'GIT_OPTIONAL_LOCKS': '0', 'GIT_CONFIG_NOSYSTEM': '1',
            'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_TERMINAL_PROMPT': '0',
            'GIT_ALLOW_PROTOCOL': 'none'}


def git(repo, *args):
    res = subprocess.run(['git', '--git-dir=' + repo, '-c', 'safe.directory=*', *args],
                         capture_output=True, env=git_env(), stdin=subprocess.DEVNULL, timeout=30)
    return res.returncode, res.stdout


def blob_hash(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def ls(build, path):
    """[(blob id, path)] for a file, or for a directory when path ends in '/'."""
    for repo in REPOS:
        if not os.path.isdir(repo):
            continue
        rc, out = git(repo, 'ls-tree', '-r', COMMITS[build], '--', path)
        if rc == 0 and out:
            rows = []
            for line in out.decode().splitlines():
                meta, name = line.split('\t', 1)
                rows.append((meta.split()[2], name))
            return rows
    return []


def load(build, path):
    """(text, blob id, origin) or raise Missing."""
    rows = [r for r in ls(build, path) if r[1] == path]
    if not rows:
        raise Missing(f'{build}:{path} is not in the pinned tree')
    blob = rows[0][0]
    if build == '58':
        name = os.path.join(TREE58, path)
        if os.path.isfile(name) and os.path.getsize(name) <= MAX_BLOB:
            with open(name, 'rb') as fh:
                data = fh.read()
            if blob_hash(data) == blob:
                return data.decode('utf-8', 'replace'), blob, 'src58'
    for repo in REPOS:
        if not os.path.isdir(repo):
            continue
        rc, data = git(repo, 'cat-file', 'blob', blob)
        if rc == 0:
            if blob_hash(data) != blob:
                raise Missing(f'{build}:{path} hash mismatch')
            return data.decode('utf-8', 'replace'), blob, os.path.relpath(repo, SUMMIT)
    raise Missing(f'{build}:{path} blob {blob} is not on this disk')


def main(argv):
    if len(argv) not in (2, 3) or argv[0] not in COMMITS:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        text, blob, origin = load(argv[0], argv[1])
    except Missing as exc:
        print(exc, file=sys.stderr)
        return 2
    if len(argv) == 3:
        print(blob, origin)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
