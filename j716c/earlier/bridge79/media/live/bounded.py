"""Size and integrity checks on the producer/consumer boundary of the media lab."""
from contextlib import contextmanager
import os
import stat

MiB = 1 << 20
FILE = 64 * MiB
CHUNK = 64 * 1024
TEXT = 256 * 1024
GRAPH = 4 * MiB


class Invalid(ValueError):
    """A producer did not return a bounded, stable, ordinary file."""


def safe_size(st, maximum, exact):
    if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.getuid()
            or not 0 < st.st_size <= maximum <= FILE or (exact is not None and st.st_size != exact)):
        raise Invalid("file owner, type, link count or length")


def identity(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


@contextmanager
def regular(path, maximum, *, exact=None):
    # O_NONBLOCK also makes a swapped-in FIFO harmless. Check before *and*
    # after open. A grown file must never increase the amount that we read.
    initial = path.lstat()
    safe_size(initial, maximum, exact)
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    with os.fdopen(fd, 'rb', buffering=0) as f:
        opened = os.fstat(fd)
        safe_size(opened, maximum, exact)
        if identity(opened) != identity(initial):
            raise Invalid('output replaced')
        yield f, opened.st_size
        if identity(os.fstat(fd)) != identity(opened) or identity(path.lstat()) != identity(opened):
            raise Invalid('output changed while reading')


def text(path, maximum=TEXT):
    with regular(path, maximum) as (f, size):
        data = f.read(size)
        if len(data) != size or f.read(1):
            raise Invalid("text length changed")
    return data.decode('utf-8')


def frames(path, frame_bytes):
    st = path.lstat()
    safe_size(st, FILE, None)
    if type(frame_bytes) is not int or frame_bytes <= 0 or st.st_size % frame_bytes:
        raise Invalid('fractional frame')
    return st.st_size // frame_bytes


def compare(a, b, frame_bytes, count):
    """Compare bytes, not hashes. A malformed stream is distinct from a pixel mismatch."""
    if any(type(v) is not int or v <= 0 for v in (frame_bytes, count)) or count > 24:
        raise Invalid("bad frame dimensions")
    size = count * frame_bytes
    with regular(a, FILE, exact=size) as (left, _), regular(b, FILE, exact=size) as (right, _):
        if os.path.samestat(os.fstat(left.fileno()), os.fstat(right.fileno())):
            raise Invalid("not independent outputs")
        for i in range(count):
            remain = frame_bytes
            while remain:
                n = min(CHUNK, remain)
                x, y = left.read(n), right.read(n)
                if len(x) != n or len(y) != n:
                    raise Invalid("short frame")
                if x != y:
                    return False, i
                remain -= n
        if left.read(1) or right.read(1):
            raise Invalid("extra frames")
    return True, None
