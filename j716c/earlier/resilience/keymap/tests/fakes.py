"""Synthetic fakes for the keymap tests: a page-granular tmpfs, file descriptors, shared mappings, pwrite with
error injection, the Hyprland SHM helpers, a Wayland client and the objects the interpreted functions use.

Nothing here touches a real file, descriptor, mapping or shared memory. The model follows Linux tmpfs:
- ftruncate only sets the size; pages are allocated on the first write or store (the files are sparse);
- a store through a MAP_SHARED mapping into an unallocated page when the filesystem is full raises SIGBUS
  (modelled as the SigBus exception);
- pwrite allocates page by page and stops at the first page it cannot allocate: it returns the bytes already
  written, or -1 with errno ENOSPC when nothing was written; it never moves the descriptor's file offset;
- an unlinked file is freed when its last descriptor and mapping are gone.
The client side follows libwayland: an event with an fd argument that cannot be dup'ed fails to marshal and the
client is disconnected.
"""
from types import SimpleNamespace

from cxxsub import Env, Function, Moved

PAGE = 4096
EINTR, EIO, EBADF, ENOMEM, EACCES, ENOTTY, ENOSPC = 4, 5, 9, 12, 13, 25, 28
STRERROR = {
    0: 'Success', EINTR: 'Interrupted system call', EIO: 'Input/output error', EBADF: 'Bad file descriptor',
    ENOMEM: 'Cannot allocate memory', EACCES: 'Permission denied', ENOTTY: 'Inappropriate ioctl for device',
    ENOSPC: 'No space left on device',
}
PROT_READ, PROT_WRITE, MAP_SHARED, FD_CLOEXEC = 1, 2, 1, 1
XKB_KEYMAP_FORMAT_TEXT_V1, XKB_KEYMAP_FORMAT_TEXT_V2 = 1, 2
WL_KEYBOARD_KEYMAP_FORMAT_NO_KEYMAP, WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1 = 0, 1
HID_INPUT_CAPABILITY_KEYBOARD = 1 << 1
LOG_DEBUG, LOG_ERR = 'DEBUG', 'ERR'


class SigBus(Exception):
    """A store into an unbacked page of a shared mapping: the compositor would die here."""

    def __init__(self, offset, length):
        super().__init__(f'SIGBUS (BUS_ADRERR) at offset {offset} of a {length}-byte MAP_SHARED mapping')
        self.offset, self.length = offset, length


class OverRead(Exception):
    """A read past the end of a source buffer (undefined behaviour in C++)."""


class MapFailed:
    def __repr__(self):
        return 'MAP_FAILED'


MAP_FAILED = MapFailed()


class Tmpfs:
    def __init__(self, pages):
        self.capacity, self.used = pages, 0

    def alloc(self):
        if self.used >= self.capacity:
            return False
        self.used += 1
        return True


class Inode:
    def __init__(self, fs):
        self.fs, self.size, self.pages, self.refs, self.linked = fs, 0, {}, 0, True

    def write(self, off, data):
        """Store data at off, allocating pages; returns the number of bytes stored before the space ran out."""
        done = 0
        while done < len(data):
            pos = off + done
            idx, start = divmod(pos, PAGE)
            if idx not in self.pages:
                if not self.fs.alloc():
                    break
                self.pages[idx] = bytearray(PAGE)
            n = min(PAGE - start, len(data) - done)
            self.pages[idx][start:start + n] = data[done:done + n]
            done += n
        self.size = max(self.size, off + done)
        return done

    def read(self, off, n):
        out = bytearray()
        end = min(off + n, self.size)
        pos = off
        while pos < end:
            idx, start = divmod(pos, PAGE)
            k = min(PAGE - start, end - pos)
            page = self.pages.get(idx)
            out += page[start:start + k] if page is not None else bytes(k)
            pos += k
        return bytes(out)

    def free_if_unused(self):
        if self.refs == 0 and not self.linked and self.pages:
            self.fs.used -= len(self.pages)
            self.pages.clear()


class OpenFile:
    def __init__(self, inode, writable):
        self.inode, self.writable, self.flags, self.offset = inode, writable, FD_CLOEXEC, 0


class Mapping:
    def __init__(self, inode, length, writable):
        self.inode, self.length, self.writable = inode, length, writable


class CPtr:
    """A const char* into a NUL-terminated buffer."""

    def __init__(self, data, off=0):
        self.data, self.off = data, off

    def __add__(self, n):
        if not isinstance(n, int):
            raise TypeError(f'pointer + {type(n).__name__}')
        return CPtr(self.data, self.off + n)

    def read(self, n):
        if n < 0 or self.off < 0 or self.off + n > len(self.data):
            raise OverRead(f'read of {n} bytes at offset {self.off} of a {len(self.data)}-byte buffer')
        return self.data[self.off:self.off + n]


class StdString:
    def __init__(self, s):
        self.s = s
        self.buf = s.encode() + b'\0'

    def length(self):
        return len(self.buf) - 1

    def c_str(self):
        return CPtr(self.buf)

    def assigned(self, value):
        return StdString(value.s if isinstance(value, StdString) else value)

    def __eq__(self, other):
        return self.s == (other.s if isinstance(other, StdString) else other)

    __hash__ = None


class Kernel:
    def __init__(self, env, pages=64):
        self.env = env
        self.fs = Tmpfs(pages)
        self.fds = {}
        self.next_fd = 10
        self.mappings = []
        self.calls = []
        self.pwrite_script = []      # per-call actions, consumed in order (see pwrite)
        self.pwrite_cap = None       # at most this many bytes per pwrite
        self.fail_write_path = {}    # n -> errno: the n-th mmap(PROT_WRITE)/pwrite call fails
        self.write_path_calls = 0
        self.fail_alloc = False
        self.filler = None

    # ---- descriptors and files
    def _open(self, inode, writable):
        fd = self.next_fd
        self.next_fd += 1
        self.fds[fd] = OpenFile(inode, writable)
        inode.refs += 1
        return fd

    def close(self, fd):
        f = self.fds.pop(fd, None)
        if f is None:
            raise AssertionError(f'close of a descriptor that is not open: {fd}')
        f.inode.refs -= 1
        f.inode.free_if_unused()

    def new_sparse_file(self, size):
        """shm_open(O_CREAT|O_EXCL) + ftruncate(size): an unallocated file of `size` bytes."""
        inode = Inode(self.fs)
        inode.size = size
        return inode

    def fill(self, free_pages):
        """Another process fills the shared tmpfs, leaving `free_pages` pages."""
        self.unfill()
        self.filler = Inode(self.fs)
        self.filler.write(0, bytes((self.fs.capacity - self.fs.used - free_pages) * PAGE))
        assert self.fs.capacity - self.fs.used == free_pages

    def unfill(self):
        if self.filler is not None:
            self.filler.linked = False
            self.filler.free_if_unused()
            self.filler = None

    def filler_pages(self):
        return len(self.filler.pages) if self.filler else 0

    def _write_path_fault(self):
        self.write_path_calls += 1
        err = self.fail_write_path.pop(self.write_path_calls, None)
        if err is not None:
            self.env.errno = err
        return err

    # ---- syscalls used by the interpreted code
    def pwrite(self, fd, buf, n, off):
        self.calls.append(('pwrite', fd, n, off))
        f = self.fds.get(fd)
        if f is None or not f.writable:
            self.env.errno = EBADF
            return -1
        if n == 0:
            raise AssertionError('pwrite of 0 bytes (the loop should have stopped)')
        data = buf.read(n)
        if self._write_path_fault() is not None:
            return -1
        action = self.pwrite_script.pop(0) if self.pwrite_script else None
        lie = 0
        if action == 'EINTR':
            self.env.errno = EINTR
            return -1
        if action == 'zero':
            return 0
        if isinstance(action, tuple) and action[0] == 'errno':
            self.env.errno = action[1]
            return -1
        if isinstance(action, tuple) and action[0] == 'cap':
            data = data[:action[1]]
        if isinstance(action, tuple) and action[0] == 'over':
            lie = action[1]
        if self.pwrite_cap is not None:
            data = data[:self.pwrite_cap]
        done = f.inode.write(off, data)
        if done == 0:
            self.env.errno = ENOSPC
            return -1
        return done + lie

    def mmap(self, addr, length, prot, flags, fd, off):
        self.calls.append(('mmap', fd, length))
        if addr is not None or off != 0 or flags != MAP_SHARED:
            raise AssertionError(f'unexpected mmap arguments {addr} {flags} {off}')
        if prot & PROT_WRITE and self._write_path_fault() is not None:
            return MAP_FAILED
        f = self.fds.get(fd)
        if f is None:
            self.env.errno = EBADF
            return MAP_FAILED
        if prot & PROT_WRITE and not f.writable:
            self.env.errno = EACCES
            return MAP_FAILED
        m = Mapping(f.inode, length, bool(prot & PROT_WRITE))
        f.inode.refs += 1
        self.mappings.append(m)
        return m

    def munmap(self, m, length):
        self.calls.append(('munmap', length))
        if m not in self.mappings or length != m.length:
            raise AssertionError('munmap of an unknown mapping or with a different length')
        self.mappings.remove(m)
        m.inode.refs -= 1
        m.inode.free_if_unused()
        return 0

    def memcpy(self, dest, src, n):
        self.calls.append(('memcpy', n))
        if not isinstance(dest, Mapping) or dest not in self.mappings or not dest.writable or n > dest.length:
            raise AssertionError('memcpy into something that is not a live writable mapping of that size')
        data = src.read(n)
        pos = 0
        while pos < n:
            idx, start = divmod(pos, PAGE)
            if idx * PAGE >= dest.inode.size:
                raise SigBus(pos, dest.length)
            if idx not in dest.inode.pages:
                if not dest.inode.fs.alloc():
                    raise SigBus(pos, dest.length)
                dest.inode.pages[idx] = bytearray(PAGE)
            k = min(PAGE - start, n - pos)
            dest.inode.pages[idx][start:start + k] = data[pos:pos + k]
            pos += k
        return dest

    # ---- the unchanged Hyprland helpers (MiscFunctions.cpp: shm_open, shm_unlink, ftruncate; no space reserved)
    def allocateSHMFile(self, length):
        self.calls.append(('allocateSHMFile', length))
        if self.fail_alloc:
            return FD(self)
        inode = self.new_sparse_file(length)
        fd = self._open(inode, True)
        inode.linked = False
        return FD(self, fd)

    def allocateSHMFilePair(self, size, rw, ro):
        self.calls.append(('allocateSHMFilePair', size))
        if self.fail_alloc:
            return False
        inode = self.new_sparse_file(size)
        rw_fd, ro_fd = self._open(inode, True), self._open(inode, False)
        inode.linked = False
        rw.assign_from(FD(self, rw_fd))
        ro.assign_from(FD(self, ro_fd))
        return True

    # ---- inspection
    def compositor_fds(self):
        return dict(self.fds)

    def keymap_pages(self, client=None):
        held = sum(len(i.pages) for i in client.held) if client else 0
        return self.fs.used - self.filler_pages() - held


class FD:
    """Hyprutils::OS::CFileDescriptor: owns a descriptor, closes it on reset() and destruction, move-only."""

    def __init__(self, kernel, fd=-1):
        self.kernel, self.fd = kernel, fd

    def isValid(self):
        return self.fd >= 0

    def get(self):
        return self.fd

    def reset(self):
        if self.fd >= 0:
            self.kernel.close(self.fd)
        self.fd = -1

    destroy = reset

    def assign_from(self, other):
        if other is self:
            return
        self.reset()
        self.fd, other.fd = other.fd, -1

    def getFlags(self):
        f = self.kernel.fds.get(self.fd)
        return -1 if f is None else f.flags

    def setFlags(self, flags):
        f = self.kernel.fds.get(self.fd)
        if f is None:
            return False
        f.flags = flags
        return True

    def writable(self):
        f = self.kernel.fds.get(self.fd)
        return f is not None and f.writable

    def contents(self):
        f = self.kernel.fds[self.fd]
        return f.inode.read(0, f.inode.size), f.inode.size


class Client:
    def __init__(self):
        self.disconnected = None
        self.held = []

    def release(self):
        for inode in self.held:
            inode.refs -= 1
            inode.free_if_unused()
        self.held = []


class Resource:
    """A wl_keyboard (or keyboard grab) resource. Events go through a libwayland-like marshaller."""

    def __init__(self, kernel, client):
        self.kernel, self.client, self.events = kernel, client, []

    def _deliverable(self):
        return self.client.disconnected is None

    def sendKeymap(self, fmt, fd, size):
        if not self._deliverable():
            return
        f = self.kernel.fds.get(fd) if isinstance(fd, int) and fd >= 0 else None
        if f is None:
            # wl_closure_marshal: wl_os_dupfd_cloexec fails -> NULL closure -> resource->client->error = true
            self.client.disconnected = f'error marshalling keymap event: cannot dup fd {fd}'
            return
        f.inode.refs += 1
        self.client.held.append(f.inode)
        self.events.append(('keymap', fmt, f.inode.read(0, size), size, f.inode.size))

    def sendModifiers(self, depressed, latched, locked, group):
        if self._deliverable():
            self.events.append(('modifiers', depressed, latched, locked, group))

    def sendRepeatInfo(self, rate, delay):
        if self._deliverable():
            self.events.append(('repeat_info', rate, delay))


class Keyboard:
    """The IKeyboard fields the functions use."""

    def __init__(self, kernel, v1, v2=None, name='synthetic-keyboard'):
        self.m_deviceName = name
        self.m_xkbKeymap = SimpleNamespace(v1=v1, v2=v1 if v2 is None else v2)
        self.m_xkbKeymapString = StdString('')
        self.m_xkbKeymapV1String = StdString(v1)
        self.m_xkbKeymapFD = FD(kernel)
        self.m_xkbKeymapV1FD = FD(kernel)
        self.m_modifiersState = SimpleNamespace(depressed=1, latched=2, locked=16, group=0)
        self.m_repeatRate, self.m_repeatDelay = 25, 600


class Grab:
    """CInputMethodKeyboardGrabV2: m_lastKeyboard, m_resource and sendMods()."""

    def __init__(self, resource):
        self.m_lastKeyboard = None
        self.m_resource = resource

    def sendMods(self, depressed, latched, locked, group):
        self.m_resource.sendModifiers(depressed, latched, locked, group)


class SeatKeyboard:
    """CWLKeyboardResource: m_lastKeymap and m_resource."""

    def __init__(self, resource):
        self.m_lastKeymap = '<none>'
        self.m_resource = resource


class Logger:
    def __init__(self, env):
        self.env, self.lines = env, []

    def log(self, level, fmt, *args):
        msg = fmt
        for a in args:
            if '{}' not in msg:
                raise AssertionError(f'too many log arguments for {fmt!r}')
            msg = msg.replace('{}', str(a), 1)
        if '{}' in msg:
            raise AssertionError(f'too few log arguments for {fmt!r}')
        self.lines.append((level, msg))
        self.env.errno = ENOTTY  # logging may clobber errno (e.g. isatty on the log target)

    def errors(self):
        return [m for lvl, m in self.lines if lvl == LOG_ERR]


def make_keymap(length, seed=0):
    """A synthetic XKB-like keymap text of exactly `length` bytes."""
    if length == 0:
        return ''
    head, body = 'xkb_keymap {\n', []
    i = 0
    while len(head) + sum(map(len, body)) < length:
        body.append(f'  key <K{seed:02d}{i:05d}> {{ [ a, A ] }};\n')
        i += 1
    return (head + ''.join(body))[:length - 1] + '\n'


class World:
    """One variant's sources wired to fresh fakes."""

    MISC, IME, KBD, SEAT = ('src/helpers/MiscFunctions.cpp', 'src/protocols/InputMethodV2.cpp',
                            'src/devices/IKeyboard.cpp', 'src/protocols/core/Seat.cpp')

    def __init__(self, sources, pages=64, budget=3_000_000):
        self.env = env = Env(step_budget=budget)
        self.kernel = k = Kernel(env, pages)
        self.log = Logger(env)
        self.client = Client()
        env.construct['CFileDescriptor'] = env.construct['Hyprutils::OS::CFileDescriptor'] = lambda: FD(k)
        env.globals.update({
            'pwrite': k.pwrite, 'mmap': k.mmap, 'munmap': k.munmap, 'memcpy': k.memcpy,
            'allocateSHMFile': k.allocateSHMFile, 'allocateSHMFilePair': k.allocateSHMFilePair,
            'free': lambda p: None, 'strerror': lambda e: STRERROR.get(e, f'Unknown error {e}'),
            'std::move': Moved,
            'xkb_keymap_get_as_string': lambda km, fmt: km.v2 if fmt == XKB_KEYMAP_FORMAT_TEXT_V2 else km.v1,
            'XKB_KEYMAP_FORMAT_TEXT_V1': XKB_KEYMAP_FORMAT_TEXT_V1, 'XKB_KEYMAP_FORMAT_TEXT_V2': XKB_KEYMAP_FORMAT_TEXT_V2,
            'PROT_READ': PROT_READ, 'PROT_WRITE': PROT_WRITE, 'MAP_SHARED': MAP_SHARED, 'MAP_FAILED': MAP_FAILED,
            'FD_CLOEXEC': FD_CLOEXEC, 'EINTR': EINTR, 'EIO': EIO,
            'WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1': WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1,
            'WL_KEYBOARD_KEYMAP_FORMAT_NO_KEYMAP': WL_KEYBOARD_KEYMAP_FORMAT_NO_KEYMAP,
            'Log::ERR': LOG_ERR, 'Log::DEBUG': LOG_DEBUG, 'Log::logger': self.log, 'LOGM': self.log.log,
            'PROTO::seat': SimpleNamespace(m_currentCaps=HID_INPUT_CAPABILITY_KEYBOARD),
            'eHIDCapabilityType::HID_INPUT_CAPABILITY_KEYBOARD': HID_INPUT_CAPABILITY_KEYBOARD,
            '__convert__std::string_view': lambda v: v.s if isinstance(v, StdString) else v,
        })
        self.has_helper = 'bool writeSHMFile(' in sources[self.MISC]
        if self.has_helper:
            env.globals['writeSHMFile'] = Function(env, sources[self.MISC], 'bool writeSHMFile(')
        self.sendKeyboardData = Function(env, sources[self.IME], 'void CInputMethodKeyboardGrabV2::sendKeyboardData(')
        self.updateKeymapFD = Function(env, sources[self.KBD], 'void IKeyboard::updateKeymapFD(')
        self.sendKeymap = Function(env, sources[self.SEAT], 'void CWLKeyboardResource::sendKeymap(')

    def resource(self):
        return Resource(self.kernel, self.client)

    def keyboard(self, v1, v2=None):
        return Keyboard(self.kernel, v1, v2)
