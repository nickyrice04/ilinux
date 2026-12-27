#!/usr/bin/python3 -IB
"""Compose the Export and Filter patch from pinned inputs. Starts no program and writes only beside this file.

compose.py check   the saved files match a fresh build, apply exactly and reverse exactly
compose.py write   write combined.patch, before.sha256 and after.sha256
"""
import difflib
import hashlib
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SHARE, FILTER = 'parity/src/share.py', 'parity/src/frame-file.py'
GUARDS = 'summit/resilience/apps/media-guards.patch'
REVIEWED = 'summit/system/media/export-filter-on-guards.patch'
PINS = {
    SHARE: '30bb42859ad2b31fa2e957172d976d7c867fcbbc2d86a3513b9aa1457fea5235',
    FILTER: '8810625115058139957c4a6ad9abfae0dc18a68499e24c14845000761dfbd9b3',
    GUARDS: '57967162f73c5a0ce7dca28e345f5b19de99d8fbe6e831f7d4cb3c5e894b7d5d',
    REVIEWED: '28b613527d76bf9ad6321a5f73109e3a8192b4e16d39c15a3f1ea551f9a9c951',
}


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def pinned(name):
    text = (ROOT/name).read_text()
    if digest(text) != PINS[name]:
        raise SystemExit('Review needed, input changed: ' + name)
    return text


def sections(patch):
    """The hunks of each file in a unified diff."""
    files, hunks = {}, None
    for line in patch.splitlines(keepends=True):
        if line.startswith('--- a/'):
            hunks = files.setdefault(line[6:].rstrip('\n'), [])
        elif line.startswith('+++ b/') and not hunks:
            continue
        elif line.startswith('@@ '):
            start = re.match(r'@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@', line)
            hunks.append((int(start[1]), int(start[2]), []))
        elif hunks:
            hunks[-1][2].append(line)
    return files


def apply(text, hunks, reverse=False):
    """Exact positions and context only. No offsets and no fuzz."""
    lines, out, at = text.splitlines(keepends=True), [], 0
    drop, add = ('+', '-') if reverse else ('-', '+')
    for old, new, body in hunks:
        start = (new if reverse else old) - 1
        out += lines[at:start]
        at = start
        for row in body:
            if row[0] in (' ', drop):
                if lines[at:at + 1] != [row[1:]]:
                    raise ValueError(f'does not apply at line {at + 1}')
                at += 1
            if row[0] in (' ', add):
                out.append(row[1:])
    return ''.join(out + lines[at:])


def edit(text, *pairs):
    for old, new in pairs:
        if text.count(old) != 1:
            raise ValueError('expected exactly one match for: ' + old[:70])
        text = text.replace(old, new)
    return text


OLD_CANCEL = '''def cancellable():
    """The first stop signal cancels. Later ones must not interrupt cleanup. Respect nohup."""
    fired=False
    def cancel(*_):
        nonlocal fired
        if not fired:
            fired=True
            raise KeyboardInterrupt
'''
NEW_CANCEL = '''QUIET=[0]
def quiet(seconds=15):QUIET[0]=max(QUIET[0],time.monotonic()+seconds)
def cancellable():
    """The first stop signal cancels. Ignore repeats during cleanup, and any while the movie gets its name.
    They work again after 15 s in case something is stuck, but not once it has the name. Respect nohup."""
    QUIET[0]=0
    def cancel(*_):
        if time.monotonic()>QUIET[0]:
            quiet()
            raise KeyboardInterrupt
'''
NEW_PUBLISH = '''@contextlib.contextmanager
def staging(folder,prefix):
    """A private folder beside the new movie. Report a failed cleanup without hiding the result."""
    tmp=tempfile.TemporaryDirectory(dir=folder,prefix=prefix,ignore_cleanup_errors=True)
    try:
        check_storage(tmp.name)
        yield tmp.name
    finally:
        quiet()
        try:tmp.cleanup()
        finally:
            if os.path.lexists(tmp.name):print('Could not remove the temporary folder '+tmp.name,file=sys.stderr)
def failure(path):
    n=ctypes.get_errno()
    return OSError(n,os.strerror(n),str(path))
def settle(fd,folders):
    """Have Linux store the movie's name. Raise unless it reports success."""
    try:
        for folder in folders:
            d=os.open(folder,os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
            try:os.fsync(d)
            finally:os.close(d)
    except OSError as e:
        if e.errno not in (errno.EACCES,errno.EPERM,errno.EINVAL,errno.EOPNOTSUPP,errno.ENOSYS):raise
        # A folder can accept files without being readable, and HFS cannot flush one. Flush the whole disk,
        # then the movie again, because FAT and exFAT empty the drive's own cache only for the second.
        if LIBC.syncfs(fd):raise failure(folder)
        os.fsync(fd)
        # Linux skips the first and still reports success if an error has made the disk read-only.
        need(not os.fstatvfs(fd).f_flag&os.ST_RDONLY,'The disk became read-only')
def named(fd,dest):
    try:return os.path.samestat(os.fstat(fd),os.lstat(dest))
    except OSError:return False
def publish(staged,dest):
    """Store the movie, name it without ever replacing a file, then store the name."""
    fd=os.open(staged,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        os.fsync(fd)
        quiet()
        try:
            os.link(staged,dest,follow_symlinks=False)
            folders=[dest.parent]
        except OSError as e:
            if e.errno not in (errno.EPERM,errno.EOPNOTSUPP,errno.ENOSYS,errno.EMLINK):raise
            # FAT, exFAT and HFS have no hard links. This rename also refuses to replace a file.
            if LIBC.renameat2(-100,os.fsencode(staged),-100,os.fsencode(dest),1):raise failure(dest)
            os.fsync(fd) # On FAT the new name leads to an empty file until this.
            folders=[dest.parent,staged.parent]
        quiet(float('inf')) # The movie has its name. Finish and report it.
        settle(fd,folders)
    except (OSError,ValueError,KeyboardInterrupt)as e:
        if not named(fd,dest):raise
        raise ValueError('The movie was written, but Linux could not confirm that it is stored'+(f' ({e})'if str(e)else '')+
            f'. Check {dest} before you unplug the drive or delete the original.')from e
    finally:
        with contextlib.suppress(OSError):os.close(fd) # The flushes above already answered for the data.
'''


def share(reviewed):
    start = reviewed.index('def publish(staged,dest):')
    end = reviewed.index('def run(q,fd,**options):')
    text = reviewed[:start] + NEW_PUBLISH + reviewed[end:]
    return edit(
        text,
        ('ctypes,errno,signal\n', 'ctypes,errno,signal,contextlib\n'),
        (OLD_CANCEL, NEW_CANCEL),
        ("        with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.eyelinux-')as tmp:\n            check_storage(tmp)\n",
         "        with staging(dest.parent,'.eyelinux-')as tmp:\n"))


def frame(reviewed, base):
    start = reviewed.index('    stopped=[]\n')
    end = reviewed.index('    try:main(sys.argv[1:])')
    text = reviewed[:start] + reviewed[end:]
    old = re.search(r"    BASE:'([0-9a-f]{64})',", text)[1]
    return edit(
        text,
        (old, base),
        ('subprocess as sp,signal,stat', 'subprocess as sp,stat'),
        ("    with sp.Popen(command,pass_fds=(fd,),stdin=sp.DEVNULL,stdout=sp.PIPE,env=ENV)as proc:",
         "    with sp.Popen(command,pass_fds=(fd,),stdin=sp.DEVNULL,stdout=sp.PIPE,env=ENV,preexec_fn=api.tied())as proc:"),
        ("    with sp.Popen(cmd,pass_fds=(fd,),stdin=sp.DEVNULL,stdout=sp.PIPE,env=ENV)as proc:",
         "    with sp.Popen(cmd,pass_fds=(fd,),stdin=sp.DEVNULL,stdout=sp.PIPE,env=ENV,preexec_fn=api.tied())as proc:"),
        ('''            for child in handles:
                try:child.wait(3)
                except sp.TimeoutExpired:child.kill();child.wait(4)
''', '''            # Share one grace period, and kill every codec before waiting on one that may be stuck.
            end=time.monotonic()+3
            for child in handles:
                try:child.wait(max(0,end-time.monotonic()))
                except sp.TimeoutExpired:child.kill()
            for child in handles:child.wait(4)
'''),
        ("    api,q=checked()\n    dest=output.absolute()", "    api,q=checked()\n    api.cancellable()\n    dest=output.absolute()"),
        ("        with tempfile.TemporaryDirectory(prefix='.eyelinux-fx-',dir=dest.parent)as tmp:\n            api.check_storage(tmp)\n",
         "        with api.staging(dest.parent,'.eyelinux-fx-')as tmp:\n"))


def versions():
    """The current, reviewed and combined text of both launchers."""
    current = {name: pinned(name) for name in (SHARE, FILTER)}
    guards, extra = sections(pinned(GUARDS)), sections(pinned(REVIEWED))
    reviewed = {name: apply(apply(text, guards[name]), extra[name]) for name, text in current.items()}
    if f"BASE:'{digest(reviewed[SHARE])}'" not in reviewed[FILTER]:
        raise SystemExit('The reviewed patches no longer pin each other.')
    done = share(reviewed[SHARE])
    return dict(current=current, reviewed=reviewed,
                combined={SHARE: done, FILTER: frame(reviewed[FILTER], digest(done))})


def outputs(texts):
    old, new = texts['current'], texts['combined']
    head = ['Export and Filter only. Replaces the parity/src part of media-guards.patch and all of\n',
            'export-filter-on-guards.patch. SHA-256 of each file before and after:\n']
    head += [f'{digest(text[name])}  {name}\n' for text in (old, new) for name in (SHARE, FILTER)]
    body = [line for name in (SHARE, FILTER) for line in difflib.unified_diff(
        old[name].splitlines(keepends=True), new[name].splitlines(keepends=True), 'a/' + name, 'b/' + name)]
    listing = [''.join(f'{digest(text[name])}  {name}\n' for name in (SHARE, FILTER)) for text in (old, new)]
    return {'combined.patch': ''.join(head + ['\n'] + body), 'before.sha256': listing[0], 'after.sha256': listing[1]}


def verify(texts, files):
    """Raise unless the files are current and the patch applies and reverses byte for byte."""
    for name, text in files.items():
        if (HERE/name).read_text() != text:
            raise ValueError(name + ' is out of date')
    hunks = sections(files['combined.patch'])
    if list(hunks) != [SHARE, FILTER]:
        raise ValueError('unexpected files in the patch')
    for name, rows in hunks.items():
        old, new = texts['current'][name], texts['combined'][name]
        if apply(old, rows) != new or apply(new, rows, reverse=True) != old:
            raise ValueError('the patch does not round-trip for ' + name)
        compile(new, name, 'exec')
    if f"BASE:'{digest(texts['combined'][SHARE])}'" not in texts['combined'][FILTER]:
        raise ValueError('Filter does not pin the new Export')


if __name__ == '__main__':
    texts = versions()
    files = outputs(texts)
    if sys.argv[1:] == ['write']:
        for name, text in files.items():
            (HERE/name).write_text(text)
    elif sys.argv[1:] != ['check']:
        raise SystemExit(__doc__)
    verify(texts, files)
    print('Current, applies exactly and reverses exactly.')
    print(files['after.sha256'], end='')
