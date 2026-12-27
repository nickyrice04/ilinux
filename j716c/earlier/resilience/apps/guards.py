"""Candidate Eyelinux media guards for Linux. No actions on import."""
import os


def check_mount(fdinfo, mountinfo):
    """Match the open directory's mount ID. An alias or a bind mount can hide tmpfs."""
    mount_id = None
    for line in fdinfo:
        if line.startswith(b'mnt_id:'):
            mount_id = line.partition(b':')[2].strip()
            break
    if mount_id and mount_id.isdigit():
        for line in mountinfo:
            if line.partition(b' ')[0] != mount_id:
                continue
            kind = line.partition(b' - ')[2].partition(b' ')[0]
            if kind in {b'tmpfs', b'ramfs', b'hugetlbfs', b'devtmpfs'}:
                raise ValueError('Choose a disk folder for the movie. This folder uses RAM.')
            if kind and kind.strip() == kind:
                return
            break
    raise ValueError('Could not verify the export filesystem. Choose a local disk folder.')


def check_storage(folder):
    """Call on the newly created private staging directory before writing any output."""
    fd = os.open(folder, os.O_DIRECTORY | os.O_PATH | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        with open(f'/proc/self/fdinfo/{fd}', 'rb') as info, open('/proc/self/mountinfo', 'rb') as mounts:
            check_mount(info, mounts)
    finally:
        os.close(fd)


def read_sidecar(source, limit):
    """Read from the exact descriptor held by runtime.Source, never reopen the name."""
    size = source.before[2]
    if not 0 < size <= limit:
        raise ValueError('Unexpected project metadata size.')
    data = os.pread(source.fd, size, 0)
    if len(data) != size:
        raise ValueError('Truncated project metadata.')
    source.verify()
    return data
