#!/usr/bin/python3 -IB
"""Build the fourth patch and the four-in-one patch from pinned inputs. Starts no program.

compose.py check   the saved files match a fresh build, and apply and reverse exactly on every tree
compose.py write   write durable.patch, combined.patch, before.sha256 and after.sha256
"""
import difflib
import hashlib
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'shotreuse/seal'))
import sealing as s  # Pins the sources, candidate.patch and reuse.patch.

h = s.h
SEAL_PIN = '6c674c4f445a3b26a432b1c9999204788d1eede71d3c06ba5f3d1389bbbd92b9'
RUNTIME, STUDIO, LEDGER, SHOTS = 'runtime.py', 'studio.py', 'shots/ledger.py', 'shots/shots.py'

OLD_SYNC = '''def sync_folder(folder):
    """Make a published name survive a power loss. The movie is already saved, so do not fail for less."""
    try:
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    except PermissionError:
        return  # A folder can accept new files without being readable.
    try:
        os.fsync(fd)
    except OSError as e:
        if e.errno != errno.EINVAL:  # Not offered by every filesystem.
            raise
    finally:
        os.close(fd)


def publish(staged, dest):
    """Commit within one filesystem. Neither operation can replace an existing name."""
    with staged.open('rb') as file:
        os.fsync(file.fileno())
    try:
        os.link(staged, dest, follow_symlinks=False)
    except OSError as e:
        if e.errno not in (errno.EPERM, errno.EOPNOTSUPP, errno.ENOSYS, errno.EMLINK):
            raise
        # USB volumes often lack hard links. Linux renameat2 provides no-replace semantics.
        try:
            rename = ctypes.CDLL(None, use_errno=True).renameat2
        except AttributeError as error:
            raise Error('This filesystem needs renameat2 or hard link support.') from error
        rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        rename.restype = ctypes.c_int
        if rename(-100, os.fsencode(staged), -100, os.fsencode(dest), 1):
            number = ctypes.get_errno()
            raise OSError(number, os.strerror(number), str(dest))
'''
NEW_SYNC = '''def settle(fd, folders):
    """Have Linux store a new name in these folders. Raise unless it reports success."""
    try:
        for folder in folders:
            parent = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
            try:
                os.fsync(parent)
            finally:
                os.close(parent)
    except OSError as e:
        if e.errno not in (errno.EACCES, errno.EPERM, errno.EINVAL, errno.EOPNOTSUPP, errno.ENOSYS):
            raise
        # The folder is unreadable, or cannot be flushed (HFS). Flush the whole disk instead, then fd,
        # because syncfs can leave FAT and exFAT changes in the drive's own cache.
        if LIBC.syncfs(fd):
            number = ctypes.get_errno()
            raise OSError(number, os.strerror(number))
        os.fsync(fd)
    # A disk that has turned read-only can report success without writing.
    need(not os.fstatvfs(fd).f_flag & os.ST_RDONLY, 'the disk became read-only')


@contextmanager
def publishing(fd, dest, kind):
    """Once fd is at dest, a failure must not read as if nothing was saved."""
    try:
        yield
    except (OSError, ValueError, KeyboardInterrupt) as e:
        try:
            there = os.path.samestat(os.fstat(fd), os.lstat(dest))
        except OSError:
            there = False
        if not there:
            raise
        reason = 'cancelled' if isinstance(e, KeyboardInterrupt) else e
        raise Error(f'The {kind} was written, but Linux could not confirm that it is stored ({reason}). '
                    f'Check {dest} before you unplug the drive or delete the original.') from e


def publish(staged, dest):
    """Commit within one filesystem and store the name. Neither operation can replace an existing name."""
    with staged.open('rb') as file:
        fd = file.fileno()
        os.fsync(fd)
        with publishing(fd, dest, 'movie'):
            folders = [dest.parent]
            try:
                os.link(staged, dest, follow_symlinks=False)
            except OSError as e:
                if e.errno not in (errno.EPERM, errno.EOPNOTSUPP, errno.ENOSYS, errno.EMLINK):
                    raise
                # USB volumes often lack hard links. Linux renameat2 provides no-replace semantics.
                try:
                    rename = ctypes.CDLL(None, use_errno=True).renameat2
                except AttributeError as error:
                    raise Error('This filesystem needs renameat2 or hard link support.') from error
                rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
                rename.restype = ctypes.c_int
                if rename(-100, os.fsencode(staged), -100, os.fsencode(dest), 1):
                    number = ctypes.get_errno()
                    raise OSError(number, os.strerror(number), str(dest))
                os.fsync(fd)  # FAT leaves the new entry empty until the file is flushed again.
                folders.append(staged.parent)  # A leftover old entry would share the movie's space.
            settle(fd, folders)
'''
OLD_BATCH = '''    if check:
        check()  # After the slow writes to disk, right before the rename.
    if rename(-100,os.fsencode(base),-100,os.fsencode(dest),1):
        value=ctypes.get_errno()
        raise OSError(value,os.strerror(value),str(dest))
    fd=os.open(dest.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
'''
NEW_BATCH = '''    fd=os.open(base,os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
    try:
        if check:
            check()  # After the slow writes to disk, right before the rename.
        with publishing(fd,dest,'batch'):
            if rename(-100,os.fsencode(base),-100,os.fsencode(dest),1):
                value=ctypes.get_errno()
                raise OSError(value,os.strerror(value),str(dest))
            os.fsync(fd)  # FAT shows an empty folder at dest until the folder itself is flushed again.
            settle(fd,(dest.parent,base.parent))
    finally:
        os.close(fd)
'''
EDITS = {
    RUNTIME: ((OLD_SYNC, NEW_SYNC),
              ('"""Executable provenance and ephemeral media device selection for Eyelinux Studio."""\n',
               '"""Executable provenance and ephemeral media device selection for Eyelinux Studio."""\n'
               'from contextlib import contextmanager\n')),
    STUDIO: (('            rt.publish(staged,dest)\n            rt.sync_folder(dest.parent)\n',
              '            rt.publish(staged,dest)\n'),
             ("        with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.eyelinux-studio-') as folder:\n",
              "        # A failed cleanup must not hide what happened to the movie.\n"
              "        with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.eyelinux-studio-',ignore_cleanup_errors=True) as folder:\n")),
    SHOTS: (("    with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.eyelinux-shots-') as folder:\n",
             "    # A failed cleanup must not hide what happened to the batch.\n"
             "    with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.eyelinux-shots-',ignore_cleanup_errors=True) as folder:\n"),),
    LEDGER: ((OLD_BATCH, NEW_BATCH),
             ('from runtime import Source, Error, need, read_sidecar, signature\n',
              'from runtime import Source, Error, need, publishing, read_sidecar, settle, signature\n')),
}


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def pristine(tree):
    folder = s.TREES[tree][0]
    return {rel: (h.SUMMIT/folder/rel).read_text() for rel in {**h.PINS, **s.EXTRA}}


def stacked(tree='main'):
    """The tree with the three earlier patches, in order."""
    return s.apply(s.base_files(tree), h.pinned(s.PATCH, SEAL_PIN))


def edited(files):
    for rel, pairs in EDITS.items():
        files = h.once(files, rel, *pairs)
    return files


def diff(old, new):
    out = []
    for rel in sorted(old):
        name = h.MEDIA + rel
        out += difflib.unified_diff(old[rel].splitlines(True), new[rel].splitlines(True), 'a/' + name, 'b/' + name)
    return ''.join(out)


def outputs():
    first, stack = pristine('main'), stacked()
    last = edited(stack)
    changed = [rel for rel in sorted(first) if first[rel] != last[rel]]
    return {'durable.patch': diff(stack, last), 'combined.patch': diff(first, last),
            'before.sha256': ''.join(f'{digest(first[rel])}  {h.MEDIA}{rel}\n' for rel in changed),
            'after.sha256': ''.join(f'{digest(last[rel])}  {h.MEDIA}{rel}\n' for rel in changed)}


def check(files):
    """h.apply wants exact line numbers. s.apply allows moved lines, as git apply does. Neither allows fuzz.

    Only combined.patch needs moved lines, for frames.py in 2.2 and 2.3."""
    for tree in s.TREES:
        first, stack = pristine(tree), stacked(tree)
        last = edited(stack)
        for start, patch, fit in ((stack, 'durable.patch', h.apply),
                                  (first, 'combined.patch', h.apply if tree == 'main' else s.apply)):
            if fit(start, files[patch]) != last or fit(last, files[patch], reverse=True) != start:
                raise SystemExit(f'{patch} does not fit {tree}')


if __name__ == '__main__':
    made = outputs()
    check(made)
    for name, text in made.items():
        if sys.argv[1:] == ['write']:
            (HERE/name).write_text(text)
        elif (HERE/name).read_text() != text:
            raise SystemExit('Saved file differs from a fresh build: ' + name)
        if name.endswith('.patch'):
            rows = text.splitlines()
            print(name, digest(text), 'files', sum(r.startswith('+++ ') for r in rows),
                  'added', sum(r[0] == '+' and not r.startswith('+++ ') for r in rows if r),
                  'removed', sum(r[0] == '-' and not r.startswith('--- ') for r in rows if r))
    print('Applies and reverses on', ', '.join(s.TREES))
