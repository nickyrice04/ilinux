#!/usr/bin/env python3
"""Resource limits for the build 79 graphics runner. Proposal, see limits/AUDIT.md.

Standard library only; nothing runs at import. install(q) applies the run-time parts to an imported qual.py and
the lab harness it reuses (summit/graphics/src/lab/gfx.py, png.py) without editing any file; uninstall() restores
the originals. bounded_run, read_bounded, preflight and sweep_stale need the call-site changes in adopt.diff.

Hard memory containment (memory.max, pids.max) belongs to a cgroup around the runner; the guard here is the early,
recorded stop that names the cause, and the backstop where no cgroup is set.
"""
import collections, ctypes, json, os, resource, selectors, shutil, signal, stat, struct, subprocess as sp, \
    threading, time, zlib

KiB, MiB, GiB = 1 << 10, 1 << 20, 1 << 30

LIMITS = {
    # private bwrap tmpfs mounts; without --size each may grow to half of RAM (62 GiB here) and there is no swap
    'tmpfs': {'/tmp': 1 * GiB, '/run': 256 * MiB, '/home': 16 * MiB, '/var': 16 * MiB},
    'tmpfs_other': 64 * MiB,    # any other --tmpfs the sandbox may add later
    'fsize': 64 * MiB,          # largest file a sandboxed client may write (stdout.txt, stderr.txt, caches)
    'capture': 4 * MiB,         # pipe capture per stream of a helper command (probe, tso-probe, modinfo)
    'text_head': 8 * MiB,       # evidence text read back by an evaluator: first part ...
    'text_tail': 8 * MiB,       # ... and last part
    'journal_lines': 200_000,   # newest kernel journal lines kept by one snapshot
    'line_bytes': 64 * KiB,     # longest journal line kept
    'watch_keep': 1000,         # KernelWatch records kept per plan (stop lines get their own budget)
    'tree_mem': 16 * GiB,       # resident memory of the sandboxed tree plus its private tmpfs pages
    'tasks': 4096,              # threads of the sandboxed tree
    'mem_floor': 12 * GiB,      # MemAvailable below this stops the step (any cause) and blocks the next one
    'evidence_free': 8 * GiB,   # free space needed on the evidence file system before a plan
    'shm_own': 64 * MiB,        # our own b79g-* scratch left in /dev/shm
    'png_bytes': 64 * MiB,      # largest PNG file and largest decoded image
    'oom_score_adj': 1000,      # the sandboxed tree is the first global-OOM victim, not the desktop
    'hz': 5,                    # limit checks per second
}

PR_SET_PDEATHSIG = 1
_LIBC = None


def _libc():
    global _LIBC
    if _LIBC is None:
        _LIBC = ctypes.CDLL(None, use_errno=True)
    return _LIBC


# ------------------------------------------------------------------------------------------- child processes
def child_limits(*, fsize=None, oom_score_adj=None, pdeathsig=signal.SIGKILL, core=0):
    """preexec_fn for Popen: no core files, a per-file write limit (SIGXFSZ, or EFBIG where ignored), a higher
    OOM score, and a parent-death signal. The parent must call Popen from a thread that outlives the child
    (PR_SET_PDEATHSIG follows the forking thread). subprocess restores SIGXFSZ to default before exec."""
    libc = _libc() if pdeathsig else None      # resolve before fork; no dlopen in the child
    parent = os.getpid()

    def pre():
        if core is not None:
            resource.setrlimit(resource.RLIMIT_CORE, (core, core))
        if fsize is not None:
            _, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
            lim = fsize if hard == resource.RLIM_INFINITY else min(fsize, hard)
            resource.setrlimit(resource.RLIMIT_FSIZE, (lim, lim))
        if oom_score_adj is not None:
            try:
                with open('/proc/self/oom_score_adj', 'r+') as f:
                    if int(f.read().strip() or 0) < oom_score_adj:   # raising needs no privilege; never lower
                        f.seek(0)
                        f.write(str(oom_score_adj))
            except (OSError, ValueError):
                pass
        if pdeathsig:
            libc.prctl(PR_SET_PDEATHSIG, int(pdeathsig), 0, 0, 0)
            if os.getppid() != parent:
                os._exit(127)
    return pre


def _exited(pid):
    """True once the child has exited, without reaping it (its pid and process group stay reserved)."""
    try:
        return os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None
    except ChildProcessError:
        return True


def kill_group(pid, sig=signal.SIGKILL):
    try:
        os.killpg(pid, sig)
        return True
    except (ProcessLookupError, PermissionError):
        return False


def bounded_run(argv, *, timeout, cap=None, env=None, cwd=None, preexec=None, grace=0.5):
    """subprocess.run(stdout=PIPE, stderr=PIPE, timeout=...) with bounded memory and no hang.
    Keeps at most `cap` bytes per stream and stops the command when a stream exceeds it ('output-cap'). The
    command runs in its own session; at the end the whole session is killed, so a descendant that keeps a pipe
    open neither blocks the caller nor survives it ('held-open')."""
    cap = LIMITS['capture'] if cap is None else cap
    t0 = time.monotonic()
    p = sp.Popen(argv, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.PIPE, env=env, cwd=cwd,
                 start_new_session=True, preexec_fn=preexec)
    keep = {p.stdout: bytearray(), p.stderr: bytearray()}
    seen = {p.stdout: 0, p.stderr: 0}
    sel = selectors.DefaultSelector()
    for f in keep:
        os.set_blocking(f.fileno(), False)
        sel.register(f, selectors.EVENT_READ)
    status, gone = 'ok', None
    try:
        while sel.get_map():
            now = time.monotonic()
            if now - t0 > timeout:
                status = 'timeout'
                break
            if gone is None and _exited(p.pid):
                gone = now
            if gone is not None and now - gone > grace:
                status = 'held-open'
                break
            for key, _ in sel.select(0.05):
                f = key.fileobj
                try:
                    chunk = os.read(f.fileno(), 65536)
                except BlockingIOError:
                    continue
                if not chunk:
                    sel.unregister(f)
                    continue
                seen[f] += len(chunk)
                room = cap - len(keep[f])
                if room > 0:
                    keep[f] += chunk[:room]
                if seen[f] > cap:
                    status = 'output-cap'
            if status == 'output-cap':
                break
    finally:
        kill_group(p.pid)
        sel.close()
        p.stdout.close()
        p.stderr.close()
        p.wait()
    return {'status': status, 'rc': p.returncode, 'stdout': bytes(keep[p.stdout]), 'stderr': bytes(keep[p.stderr]),
            'stdout_bytes': seen[p.stdout], 'stderr_bytes': seen[p.stderr], 'wall_s': round(time.monotonic() - t0, 3)}


def iter_lines(f, max_line):
    """Lines of a binary stream, each at most max_line bytes; yields (line, truncated)."""
    while True:
        line = f.readline(max_line + 1)
        if not line:
            return
        if len(line) > max_line and not line.endswith(b'\n'):
            while True:                                   # drop the rest of an over-long line
                rest = f.readline(max_line + 1)
                if not rest or rest.endswith(b'\n'):
                    break
            yield line[:max_line], True
        else:
            yield line.rstrip(b'\n'), False


def stream_lines(argv, on_line, *, timeout, max_line=None, env=None):
    """Runs argv and hands each stdout line to on_line(bytes, truncated) without keeping the output."""
    max_line = LIMITS['line_bytes'] if max_line is None else max_line
    t0 = time.monotonic()
    p = sp.Popen(argv, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.DEVNULL, env=env, start_new_session=True)
    timer = threading.Timer(timeout, kill_group, (p.pid,))
    timer.start()
    n = 0
    try:
        for line, cut in iter_lines(p.stdout, max_line):
            n += 1
            on_line(line, cut)
    finally:
        timer.cancel()
        kill_group(p.pid)
        p.stdout.close()
        p.wait()
    late = time.monotonic() - t0 >= timeout
    return {'status': 'timeout' if late else 'ok', 'rc': p.returncode, 'lines': n,
            'wall_s': round(time.monotonic() - t0, 3)}


# ------------------------------------------------------------------------------------------- files
def read_bounded(path, head=None, tail=None):
    """Text of a file, at most head + tail bytes of it. Returns (text, info); info['truncated'] says whether the
    middle was left out, which a caller must treat as a problem of its own."""
    head = LIMITS['text_head'] if head is None else head
    tail = LIMITS['text_tail'] if tail is None else tail
    with open(path, 'rb') as f:
        size = os.fstat(f.fileno()).st_size
        if size <= head + tail:
            data = f.read(head + tail)
            return data.decode('utf-8', 'replace'), {'bytes': size, 'truncated': False}
        a = f.read(head)
        f.seek(size - tail)
        b = f.read(tail)
    mark = f'\n[b79limits: {size - head - tail} bytes of {size} omitted]\n'
    return a.decode('utf-8', 'replace') + mark + b.decode('utf-8', 'replace'), {'bytes': size, 'truncated': True}


PNG_SIG = b'\x89PNG\r\n\x1a\n'


def png_check(path, max_bytes=None):
    """Refuses a PNG whose file, declared image, or inflated data exceed max_bytes, before anything is decoded."""
    max_bytes = LIMITS['png_bytes'] if max_bytes is None else max_bytes
    size = os.stat(path).st_size
    if size > max_bytes:
        raise ValueError(f'png file of {size} bytes exceeds {max_bytes}')
    with open(path, 'rb') as f:
        data = f.read(max_bytes + 1)
    if data[:8] != PNG_SIG:
        raise ValueError('not png')
    pos, expect, produced, z, dims = 8, None, 0, zlib.decompressobj(), None
    while pos + 8 <= len(data):
        n, kind = struct.unpack('>I4s', data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if kind == b'IHDR':
            w, h, depth, ctype, _, _, inter = struct.unpack('>IIBBBBB', body[:13])
            ch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype, 4)
            row = (w * ch * depth + 7) // 8
            decoded = w * h * max(ch, 4) * max(1, depth // 8)
            if not w or not h or decoded > max_bytes:
                raise ValueError(f'png {w}x{h} decodes to {decoded} bytes, more than {max_bytes}')
            expect = (row + 1) * h * (2 if inter else 1)
            dims = (w, h)
        elif kind == b'IDAT':
            if expect is None:
                raise ValueError('png data before its header')
            produced += len(z.decompress(body, expect + 1 - produced))
            if produced > expect or z.unconsumed_tail:
                raise ValueError(f'png data inflates beyond the {expect} bytes its header declares')
        elif kind == b'IEND':
            break
        pos += 12 + n
    if dims is None:
        raise ValueError('png without header')
    return {'w': dims[0], 'h': dims[1], 'inflated': produced}


def guarded_png_read(read, max_bytes=None):
    def guarded(path):
        png_check(path, max_bytes)
        return read(path)
    guarded.__wrapped__ = read
    return guarded


# ------------------------------------------------------------------------------------------- tmpfs and space
def add_tmpfs_sizes(cmd, sizes=None, other=None):
    """bwrap argv with --size before every --tmpfs that has none (options before '--' only)."""
    sizes = LIMITS['tmpfs'] if sizes is None else sizes
    other = LIMITS['tmpfs_other'] if other is None else other
    out, i, sized = [], 0, False
    while i < len(cmd):
        a = cmd[i]
        if a == '--':
            out += cmd[i:]
            break
        if a == '--size' and i + 1 < len(cmd):
            out += [a, cmd[i + 1]]
            sized, i = True, i + 2
            continue
        if a == '--tmpfs' and i + 1 < len(cmd):
            if not sized:
                out += ['--size', str(int(sizes.get(cmd[i + 1], other)))]
            out += [a, cmd[i + 1]]
            sized, i = False, i + 2
            continue
        out.append(a)
        sized = False if a.startswith('--') else sized
        i += 1
    return out


def sized_sandbox(sandbox, sizes=None, other=None):
    def wrapped(*a, **kw):
        return add_tmpfs_sizes(sandbox(*a, **kw), sizes, other)
    wrapped.__wrapped__ = sandbox
    return wrapped


def meminfo(path='/proc/meminfo'):
    out = {}
    with open(path) as f:
        for line in f:
            k, _, v = line.partition(':')
            parts = v.split()
            if parts and parts[0].isdigit():
                out[k] = int(parts[0]) * (1024 if len(parts) > 1 and parts[1] == 'kB' else 1)
    return out


def own_scratch(root='/dev/shm', prefix='b79g-'):
    """Bytes held by our own prefix entries under a tmpfs (directories walked without following links)."""
    total, uid = 0, os.getuid()
    try:
        names = [n for n in os.listdir(root) if n.startswith(prefix)]
    except OSError:
        return 0
    for n in names:
        p = os.path.join(root, n)
        try:
            st = os.lstat(p)
        except OSError:
            continue
        if st.st_uid != uid:
            continue
        if stat.S_ISDIR(st.st_mode):
            for d, _, files in os.walk(p):
                for x in files:
                    try:
                        total += os.lstat(os.path.join(d, x)).st_blocks * 512
                    except OSError:
                        pass
        else:
            total += st.st_blocks * 512
    return total


def sweep_stale(root='/dev/shm', prefix='b79g-', older_s=3600, now=None, apply=True):
    """Removes our own prefix entries older than older_s (left by a killed run). Returns the names; with
    apply=False only lists them."""
    now = time.time() if now is None else now
    gone, uid = [], os.getuid()
    try:
        names = sorted(n for n in os.listdir(root) if n.startswith(prefix))
    except OSError:
        return gone
    for n in names:
        p = os.path.join(root, n)
        try:
            st = os.lstat(p)
        except OSError:
            continue
        if st.st_uid != uid or now - st.st_mtime < older_s:
            continue
        if not apply:
            gone.append(n)
            continue
        if stat.S_ISDIR(st.st_mode):
            shutil.rmtree(p, ignore_errors=True)
        else:
            os.unlink(p)
        gone.append(n)
    return gone


def size_text(n):
    for unit, k in (('GiB', GiB), ('MiB', MiB), ('KiB', KiB)):
        if n >= k:
            return f'{n / k:.1f} {unit}'
    return f'{n} B'


def preflight(evidence, lim=None, *, meminfo_path='/proc/meminfo', shm='/dev/shm', prefix='b79g-'):
    """Before a plan and before every GPU step: free space for evidence, available memory, and our own tmpfs
    scratch. Returns {'problems': [...], ...}; any problem means not ready."""
    lim = LIMITS if lim is None else lim
    v = os.statvfs(evidence)
    free = v.f_bavail * v.f_frsize
    avail = meminfo(meminfo_path).get('MemAvailable')
    own = own_scratch(shm, prefix)
    problems = []
    if free < lim['evidence_free']:
        problems.append(f'evidence file system has {size_text(free)} free, needs {size_text(lim["evidence_free"])}')
    if avail is None or avail < lim['mem_floor']:
        problems.append(f'MemAvailable {size_text(avail or 0)}, needs {size_text(lim["mem_floor"])}')
    if own > lim['shm_own']:
        problems.append(f'{size_text(own)} of {prefix}* scratch in {shm}, at most {size_text(lim["shm_own"])}')
    return {'problems': problems, 'evidence_free_gib': round(free / GiB, 1),
            'mem_available_gib': round((avail or 0) / GiB, 1), 'shm_own_mib': round(own / MiB, 1)}


# ------------------------------------------------------------------------------------------- process tree
def descendants(root):
    kids = {}
    for d in os.listdir('/proc'):
        if d.isdigit():
            try:
                with open(f'/proc/{d}/stat') as f:
                    ppid = int(f.read().rsplit(')', 1)[1].split()[1])
            except (OSError, IndexError, ValueError):
                continue
            kids.setdefault(ppid, []).append(int(d))
    out, todo = [], [root]
    while todo:
        p = todo.pop()
        out.append(p)
        todo.extend(kids.get(p, []))
    return out


class TreeLimits:
    """Memory, tmpfs and task use of a process tree, against LIMITS. check(pid) -> (reason or None, usage)."""

    def __init__(self, lim=None, *, tree=descendants, meminfo_path='/proc/meminfo'):
        self.lim = LIMITS if lim is None else lim
        self.tree, self.meminfo_path = tree, meminfo_path
        self.mounts = tuple(self.lim['tmpfs'])
        self.own = set()
        for m in self.mounts:
            try:
                self.own.add(os.stat(m).st_dev)
            except OSError:
                pass
        self.peak = {'tree_mem': 0, 'rss': 0, 'tmpfs': 0, 'tasks': 0, 'mem_available_min': None}

    def usage(self, pid):
        rss = tasks = tmpfs = 0
        devs = set()
        pids = self.tree(pid)
        for p in pids:
            try:
                with open(f'/proc/{p}/status') as f:
                    for line in f:
                        if line.startswith('VmRSS:'):
                            rss += int(line.split()[1]) * 1024
                        elif line.startswith('Threads:'):
                            tasks += int(line.split()[1])
            except (OSError, ValueError, IndexError):
                continue
            for m in self.mounts:          # the sandbox's private tmpfs, seen through the process root
                path = f'/proc/{p}/root{m}'
                try:
                    dev = os.stat(path).st_dev
                    if dev in self.own or dev in devs:
                        continue
                    devs.add(dev)
                    v = os.statvfs(path)
                    tmpfs += (v.f_blocks - v.f_bfree) * v.f_frsize
                except OSError:
                    continue
        avail = meminfo(self.meminfo_path).get('MemAvailable')
        return {'procs': len(pids), 'rss': rss, 'tmpfs': tmpfs, 'tree_mem': rss + tmpfs, 'tasks': tasks,
                'mem_available': avail}

    def check(self, pid):
        u = self.usage(pid)
        pk = self.peak
        for k in ('tree_mem', 'rss', 'tmpfs', 'tasks'):
            pk[k] = max(pk[k], u[k])
        if u['mem_available'] is not None:
            pk['mem_available_min'] = u['mem_available'] if pk['mem_available_min'] is None else \
                min(pk['mem_available_min'], u['mem_available'])
        if u['tree_mem'] > self.lim['tree_mem']:
            return 'mem-tree', u
        if u['tasks'] > self.lim['tasks']:
            return 'tasks', u
        if u['mem_available'] is not None and u['mem_available'] < self.lim['mem_floor']:
            return 'mem-low', u
        return None, u

    def summary(self):
        pk = self.peak
        return {'tree_mem_mib': round(pk['tree_mem'] / MiB, 1), 'rss_mib': round(pk['rss'] / MiB, 1),
                'tmpfs_kib': round(pk['tmpfs'] / KiB, 1), 'tasks': pk['tasks'],
                'mem_available_min_gib': None if pk['mem_available_min'] is None else
                round(pk['mem_available_min'] / GiB, 2)}


def limited_guard(base, lim=None, *, meminfo_path='/proc/meminfo'):
    """Subclass of the lab Sampler (qual.py's Guard) that also stops a trial on mem-tree, tasks or mem-low. The
    reason reaches the result as status 'guard:<reason>', i.e. a safety stop of that kind, and the peaks are
    added to the sensor rows (sensors.jsonl)."""
    lim = LIMITS if lim is None else lim

    class LimitedGuard(base):
        def run(self):
            tl = TreeLimits(lim, meminfo_path=meminfo_path)
            self.limits = tl

            def side():
                while not self.stop.is_set():
                    pid = self.root_pid_fn()
                    if pid:
                        try:
                            reason, _ = tl.check(pid)
                        except OSError:
                            reason = None
                        if self.rows:
                            self.rows[-1]['limits'] = tl.summary()
                        if reason and self.over is None:
                            self.over = reason
                    self.stop.wait(1 / lim['hz'])
            threading.Thread(target=side, daemon=True, name='b79limits').start()
            super().run()
    LimitedGuard.__name__ = LimitedGuard.__qualname__ = f'Limited{base.__name__}'
    return LimitedGuard


# ------------------------------------------------------------------------------------------- kernel journal
class Lines(list):
    """A list of the newest lines plus how many there were in total."""
    total = 0
    truncated = False


def kernel_snapshot(*, argv=None, keep=None, max_line=None, timeout=30):
    """Bounded replacement of qual.kernel_snapshot: one streamed journalctl call instead of two buffered ones;
    returns (all lines, error-level lines), each the newest `keep`."""
    keep = LIMITS['journal_lines'] if keep is None else keep
    argv = argv or ['/usr/bin/journalctl', '-b', '-k', '--no-pager', '-o', 'json', '--output-fields=MESSAGE,PRIORITY']
    every, err = collections.deque(maxlen=keep), collections.deque(maxlen=keep)
    n = {'all': 0, 'err': 0}

    def take(raw, _cut):
        try:
            d = json.loads(raw)
        except ValueError:
            return
        msg = d.get('MESSAGE') or ''
        if isinstance(msg, list):
            msg = bytes(x & 255 for x in msg).decode('utf-8', 'replace')
        try:
            pri = int(d.get('PRIORITY', 6))
        except (TypeError, ValueError):
            pri = 6
        for line in str(msg).splitlines() or ['']:
            every.append(line)
            n['all'] += 1
            if pri <= 3:
                err.append(line)
                n['err'] += 1
    r = stream_lines(argv, take, timeout=timeout, max_line=max_line)
    a, e = Lines(every), Lines(err)
    a.total, e.total = n['all'], n['err']
    a.truncated, e.truncated = n['all'] > len(a), n['err'] > len(e)
    a.status = e.status = r['status']
    return a, e


def new_lines(a, b):
    """Lines of b that are not in a, as a multiset: O(len(a) + len(b)) where qual.new_lines rebuilds set(a) for
    every line of b. Also exact for two newest-N windows of one log, and repeated identical lines count."""
    if b[:len(a)] == a:
        return list(b[len(a):])
    left = collections.Counter(a)
    out = []
    for line in b:
        if left[line] > 0:
            left[line] -= 1
        else:
            out.append(line)
    return out


def bounded_kernel_watch(q, lim=None, argv=None):
    """qual.KernelWatch with bounded records, bounded line length and a parent-death signal for journalctl."""
    lim = LIMITS if lim is None else lim
    keep, max_line = lim['watch_keep'], lim['line_bytes']

    class BoundedKernelWatch(q.KernelWatch):
        ARGV = argv or ['/usr/bin/journalctl', '-k', '-f', '-n', '0', '-o', 'json', '--output-fields=MESSAGE,PRIORITY']

        def __init__(self):
            super().__init__()
            self.total = self.stops = self.dropped = 0

        def begin(self):
            self.proc = sp.Popen(self.ARGV, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.DEVNULL,
                                 preexec_fn=child_limits(pdeathsig=signal.SIGTERM))
            self.start()
            time.sleep(0.5)
            return self

        def run(self):
            for raw, _cut in iter_lines(self.proc.stdout, max_line):
                try:
                    d = json.loads(raw)
                except ValueError:
                    continue
                msg = d.get('MESSAGE') or ''
                if isinstance(msg, list):
                    msg = bytes(x & 255 for x in msg).decode('utf-8', 'replace')
                try:
                    pri = int(d.get('PRIORITY', 6))
                except (TypeError, ValueError):
                    pri = 6
                stop = q.kernel_line_stops(str(msg), pri)
                self.total += 1
                self.stops += bool(stop)
                if (len(self.lines) < keep) or (stop and self.stops <= keep):
                    self.lines.append({'t': round(time.time(), 2), 'priority': pri, 'stop': stop,
                                       'message': q.scrub(str(msg))[:300]})
                else:
                    self.dropped += 1
                if stop and self.hit is None:
                    self.hit = q.scrub(str(msg))[:300]
    return BoundedKernelWatch


def ready_with_limits(wait_ready, evidence, lim=None, **kw):
    """qual.wait_ready that also needs preflight(): not ready below the memory floor, without evidence space, or
    with our own tmpfs scratch left over."""
    def wrapped(ctx, max_wait=30):
        state = wait_ready(ctx, max_wait)
        pre = preflight(evidence, lim, **kw)
        state['limits'] = pre
        if pre['problems']:
            state['ready'] = False
        return state
    wrapped.__wrapped__ = wait_ready
    return wrapped


# ------------------------------------------------------------------------------------------- install
_SAVED = []


def install(q, lim=None, *, meminfo_path='/proc/meminfo'):
    """Applies the run-time limits to an imported qual.py. Idempotent; uninstall() restores every original."""
    if _SAVED:
        return _SAVED[0][3]
    lim = dict(LIMITS, **(lim or {}))
    gfx = q.lab()
    import png          # the lab's png.py, on sys.path after q.lab()
    patches = [
        (gfx, 'sandbox', sized_sandbox(gfx.sandbox, lim['tmpfs'], lim['tmpfs_other'])),
        (gfx, '_no_core', child_limits(fsize=lim['fsize'], oom_score_adj=lim['oom_score_adj'])),
        (gfx, 'Sampler', limited_guard(gfx.Sampler, lim, meminfo_path=meminfo_path)),
        (png, 'read', guarded_png_read(png.read, lim['png_bytes'])),
        (q, 'new_lines', new_lines),
        (q, 'kernel_snapshot', lambda: kernel_snapshot(keep=lim['journal_lines'], max_line=lim['line_bytes'])),
        (q, 'KernelWatch', bounded_kernel_watch(q, lim)),
        (q, 'wait_ready', ready_with_limits(q.wait_ready, q.EVID, lim, meminfo_path=meminfo_path)),
    ]
    for obj, name, new in patches:
        _SAVED.append((obj, name, getattr(obj, name), lim))
        setattr(obj, name, new)
    return lim


def uninstall():
    while _SAVED:
        obj, name, old, _ = _SAVED.pop()
        setattr(obj, name, old)


if __name__ == '__main__':
    import sys
    if sys.argv[1:2] == ['preflight']:
        ev = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                 '..', 'evidence')
        r = preflight(ev)
        print(json.dumps(dict(r, limits={k: v for k, v in LIMITS.items() if k != 'tmpfs'},
                              tmpfs=LIMITS['tmpfs'])))
        sys.exit(1 if r['problems'] else 0)
    if sys.argv[1:2] == ['sweep']:       # dry run unless --apply
        names = sweep_stale(apply='--apply' in sys.argv)
        print(json.dumps({'root': '/dev/shm', 'prefix': 'b79g-', 'older_s': 3600, 'applied': '--apply' in sys.argv,
                          'entries': names}))
        sys.exit(0)
    print(__doc__)
    print('commands: preflight [EVIDENCE_DIR] | sweep [--apply]')
