# Separate warm client path. Legacy clients can continue to use inhibit().
# No global watches, no helper thread, no reliance on wall-clock ordering.
import select
import struct

THERMAL = REQUEST.with_name('thermal.json')
_BASE = 2100000
_CAPS = [1992000, 1992000, 1980000]
_EVENT = struct.Struct('iIII')
_MODIFY, _MOVED_TO = 2, 0x80
_GONE = 0x400 | 0x800 | 0x2000 | 0x4000 | 0x8000
_REQUEST_CHANGE = _MODIFY | 4 | 0x40 | _MOVED_TO | 0x100 | 0x200


def _file(path, size=4096):
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise RuntimeError('CPU coordination file changed')
        raw = os.read(fd, size+1)
        if not raw or len(raw) > size:
            raise RuntimeError('CPU coordination read')
        return raw
    finally:
        os.close(fd)


def _generation(path):
    st = path.stat(follow_symlinks=False)
    return (st.st_dev, st.st_ino)


def _paused():
    state = json.loads(_file(STATUS))
    return (state['state'] in ('inhibited', 'external control')
            and state.get('request_khz') == _BASE)


def _stock():
    return int(_file(REQUEST, 24)) == _BASE and _paused()


def _applied():
    thermal = json.loads(_file(THERMAL, 8192))
    return (thermal.get('requested_khz') == _BASE and thermal.get('cap_khz') == _CAPS[0]
            and [int(_file(POLS/f'policy{i}/scaling_max_freq', 64)) for i in (0,6,12)] == _CAPS)


class Handoff:
    """One instance per sequential controller. Create before the first job."""
    def __init__(self, events=True):
        self.fd = -1
        self.ack = False
        self.pid = os.getpid()
        self.supported = bool(events)
        if events:
            self._watch()

    def close(self):
        fd, self.fd, self.ack = self.fd, -1, False
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass

    def _watch(self):
        try:
            self.paths = (REQUEST.parent, STATUS.parent)
            self.ids = tuple(map(_generation, self.paths))
            import ctypes
            libc = ctypes.CDLL(None)
            self.fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
            if self.fd < 0:
                return
            def add(path, mask):
                wd = libc.inotify_add_watch(self.fd, os.fsencode(path),
                                            mask | 0x400 | 0x800 | 0x01000000 | 0x02000000)
                if wd < 0:
                    raise OSError('missing watch')
                return wd
            self.manager = add(self.paths[0], _REQUEST_CHANGE)
            self.governor = add(self.paths[1], _MOVED_TO)
            if self.manager == self.governor or tuple(map(_generation,self.paths)) != self.ids:
                self.close()
        except (AttributeError, ValueError, OSError):
            self.close()

    def _events(self, data):
        pos = 0
        if not data:
            raise ValueError('closed')
        while pos < len(data):
            wd, mask, _, n = _EVENT.unpack_from(data, pos)
            pos += _EVENT.size
            if (mask & _GONE or wd not in (self.manager,self.governor)
                    or n == 0 or n % 4 or pos+n > len(data) or data[pos+n-1] != 0):
                raise ValueError('event loss')
            name = data[pos:pos+n].rstrip(b'\0')
            pos += n
            if wd != self.manager:
                continue
            if name == os.fsencode(REQUEST.name):
                if mask != _MODIFY:
                    raise ValueError('request replaced')
                self.ack = False
            elif name == os.fsencode(THERMAL.name):
                if mask != _MOVED_TO:
                    raise ValueError('receipt replaced unexpectedly')
                # rename follows the cap writes. Every older request read
                # by this single-threaded manager has finished by this point.
                self.ack = True

    def drain(self):
        if self.fd < 0:
            return False
        try:
            if os.getpid() != self.pid or tuple(map(_generation,self.paths)) != self.ids:
                raise ValueError('watch lost')
            for _ in range(4):
                try:
                    data = os.read(self.fd, 8192)
                except BlockingIOError:
                    return self.ack
                self._events(data)
        except (OSError, ValueError, struct.error):
            pass
        except BaseException:
            self.close()
            raise
        self.close()
        return False

    def _wait(self, seconds):
        if seconds <= 0:
            return
        if self.fd >= 0:
            try:
                select.select([self.fd], [], [], seconds)
                return
            except (ValueError, OSError):
                self.close()
        time.sleep(seconds)

    def _ready(self, deadline):
        previous = None
        burst = 0
        start = time.monotonic()
        try:
            while time.monotonic() < deadline:
                # We hold the shared lock. The governor needs it exclusively
                # to raise and cannot do so now. Once the request is stock
                # we can track a new thermal cycle even before status catches
                # up. Never return without rechecking the published status.
                if int(_file(REQUEST, 24)) == _BASE:
                    if previous is None:
                        # Hold this inode open. Seeing its successor is a
                        # fallback fence even if the watch was never usable.
                        previous = os.open(THERMAL, os.O_RDONLY | os.O_NONBLOCK |
                                            os.O_CLOEXEC | os.O_NOFOLLOW)
                        old = os.fstat(previous)
                    seen = self.drain()
                    if _paused() and (seen or not os.path.samestat(old, THERMAL.stat(follow_symlinks=False))):
                        if _applied() and _stock() and time.monotonic() < deadline:
                            return
                else:
                    if previous is not None:
                        os.close(previous)
                        previous = None
                    self.drain()
                now = time.monotonic()
                if now-start >= .080:
                    burst, start = 0, now
                burst += 1
                if burst > 8:
                    time.sleep(max(0., min(start+.080,deadline)-now))
                else:
                    self._wait(min(.08,deadline-now))
            raise RuntimeError('Waiting for stock CPU limits timed out')
        finally:
            if previous is not None:
                os.close(previous)

    def inhibit(self):
        try:
            f = INHIBIT.open('rb')
        except FileNotFoundError:
            return None
        try:
            if self.fd < 0 and self.supported:
                self._watch()
            end = time.monotonic()+6
            while True:
                try:
                    fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= end:
                        raise RuntimeError('CPU service did not yield')
                    time.sleep(.025)
            self._ready(end)
            if not os.path.samestat(os.fstat(f.fileno()), INHIBIT.stat(follow_symlinks=False)):
                raise RuntimeError('CPU service changed')
            return f
        except BaseException:
            self.close()
            f.close()
            raise
