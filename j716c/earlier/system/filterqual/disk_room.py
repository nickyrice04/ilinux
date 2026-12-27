"""One private folder on the internal disk for test movies. Limited in size, never in RAM, removed afterwards."""
import contextlib,os,re,resource,shutil,stat
from pathlib import Path
ROOM=Path(__file__).resolve().parents[1]/'runs/media-test'
SPARE=10<<30 # Always leave this much of the disk free.
FILE=64<<20 # The largest saved test movie is under 1 MB.
MORE=192<<20 # All files together may pass the limit for one file by this much.
OPEN=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
def need(ok,why):
    if not ok:raise ValueError(why)
def mounts(fd):
    with open(f'/proc/self/fdinfo/{fd}','rb')as info,open('/proc/self/mountinfo','rb')as table:
        return info.read().splitlines(),table.read().splitlines()
def disk(fd):
    """Accept only a familiar filesystem on the internal drive. Refuse RAM, network, FUSE and anything unclear."""
    info,table=mounts(fd)
    ids=[line.split()[1:]for line in info if line.startswith(b'mnt_id:')]
    rows=[line for line in table if [line.split(b' ',1)[0]]in ids]
    need(len(ids)==len(rows)==1,'Could not identify the disk for test movies')
    kind,source=(rows[0].partition(b' - ')[2].split(b' ')+[b'',b''])[:2]
    need(kind in (b'btrfs',b'ext4',b'xfs')and re.fullmatch(rb'/dev/(nvme\d+n\d+(p\d+)?|dm-\d+|mapper/[\w.-]+)',source),
        'Test movies need the internal disk, not '+(kind+b' on '+source).decode(errors='replace'))
def free(fd):
    s=os.fstatvfs(fd)
    return s.f_bavail*s.f_frsize
def private(fd,path):
    s=os.fstat(fd)
    need(path==path.resolve()and os.path.samestat(s,os.lstat(path))and s.st_uid==os.getuid()and not s.st_mode&0o077,
        f'{path} must be a private folder, not a link')
def used(fd):
    """Bytes in the folder. Never follow a link. The tools may remove a file while this looks."""
    total=0
    for _,_,names,at in os.fwalk('.',dir_fd=fd):
        for name in names:
            with contextlib.suppress(FileNotFoundError):total+=os.stat(name,dir_fd=at,follow_symlinks=False).st_size
    return total
@contextlib.contextmanager
def folder(each=FILE):
    """Hold ROOM for one test. Yield its path and a check to call while the test runs.
    Linux stops this process and its children from growing any file past EACH bytes."""
    parent=os.open(ROOM.parent,OPEN)
    try:
        private(parent,ROOM.parent)
        disk(parent)
        need(free(parent)>=SPARE+each+MORE,'Not enough free disk space for test movies')
        try:os.mkdir(ROOM.name,0o700,dir_fd=parent)
        except FileExistsError:
            raise ValueError(f'Another test is running, or one was killed and left {ROOM}. Remove it only if none is running.')from None
        old=resource.getrlimit(resource.RLIMIT_FSIZE)
        room=None
        try:
            room=os.open(ROOM.name,OPEN,dir_fd=parent)
            private(room,ROOM)
            def check():
                need(used(room)<=each+MORE,'The test wrote too much')
                need(free(room)>=SPARE,'The disk is running out of space')
            resource.setrlimit(resource.RLIMIT_FSIZE,(each if old[0]==resource.RLIM_INFINITY else min(each,old[0]),old[1]))
            yield ROOM,check
            check()
        finally:
            # A failed removal raises, so the test cannot pass, and the next one refuses to start.
            resource.setrlimit(resource.RLIMIT_FSIZE,old)
            if room is not None:os.close(room)
            shutil.rmtree(ROOM.name,dir_fd=parent)
    finally:os.close(parent)
def inside(path):
    """For the test program. Refuse to write unless folder() holds this place and its limit applies."""
    need(ROOM in (path,path.parent)and resource.getrlimit(resource.RLIMIT_FSIZE)[0]!=resource.RLIM_INFINITY,
        'Start this from frame-jobs.py')
    fd=os.open(path,OPEN)
    try:
        private(fd,path)
        disk(fd)
    finally:os.close(fd)
