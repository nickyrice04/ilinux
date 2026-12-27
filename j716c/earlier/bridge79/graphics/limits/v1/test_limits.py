#!/usr/bin/env python3
"""Tests of limits/b79limits.py on very small synthetic fakes. No GPU, no render node, no application, no
download. Scratch goes to limits/scratch on disk; the only tmpfs data is at most 512 KiB inside private bwrap
mounts that vanish with the sandbox. Every limit is tested with a control that shows the unlimited behaviour.

    nice -n 19 python3 -IB limits/test_limits.py [--only U5,E1] [--json limits/evidence/test-<stamp>.json]
Exit 0 when every case gives the expected result, 1 otherwise.
"""
import json, os, signal, struct, subprocess as sp, sys, threading, time, zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import b79limits as L  # noqa: E402

SCR = HERE / 'scratch'
PY = '/usr/bin/python3'
KiB, MiB = L.KiB, L.MiB
ROWS = []
MARK = 'b79lim-fake'           # in every fake's argv, to find leftovers


def check(name, ok, want, got):
    ROWS.append({'name': name, 'ok': bool(ok), 'want': want, 'got': got})
    print(f'{"ok  " if ok else "FAIL"} {name}: want {want}; got {got}', flush=True)


def fresh(name):
    d = SCR / name
    if d.exists():
        sp.run(['/usr/bin/rm', '-rf', '--one-file-system', str(d)], check=True)
    d.mkdir(parents=True)
    return d


def alive(pid):
    try:
        with open(f'/proc/{pid}/stat') as f:
            return f.read().rsplit(')', 1)[1].split()[0] != 'Z'
    except OSError:
        return False


def leftovers():
    """Fake processes still running: an argument that starts with the marker line of a fake (python3 -c or
    sh -c code). Matching the marker anywhere in a command line would also hit an unrelated shell that merely
    mentions it."""
    out = []
    for d in os.listdir('/proc'):
        if not d.isdigit() or int(d) == os.getpid():
            continue
        try:
            with open(f'/proc/{d}/cmdline', 'rb') as f:
                args = f.read().split(b'\0')
            if os.stat(f'/proc/{d}').st_uid != os.getuid():
                continue
        except OSError:
            continue
        if any(a.startswith((f'# {MARK}'.encode(), f': {MARK}'.encode())) for a in args) and alive(int(d)):
            out.append(int(d))
    return out


def qual():
    if 'qual' not in sys.modules:
        sys.path.insert(0, str(ROOT))
        import qual  # noqa: F401
    return sys.modules['qual']


# ------------------------------------------------------------------------------------------- units
def u1_tmpfs_sizes():
    q = qual()
    gfx = q.lab()
    d = fresh('u1')
    raw = gfx.sandbox(d / 'home', d / 'out', binds=(), display=None, gpu=False)
    sized = L.add_tmpfs_sizes(raw)
    tm = [raw[i + 1] for i, a in enumerate(raw) if a == '--tmpfs']
    check('U1a control: the lab sandbox mounts tmpfs without --size', tm and '--size' not in raw,
          'tmpfs present, no --size', {'tmpfs': tm, 'size_flags': raw.count('--size')})
    got = {sized[i + 3]: int(sized[i + 1]) for i, a in enumerate(sized) if a == '--size'}
    check('U1b every tmpfs gets its size', got == {m: L.LIMITS['tmpfs'].get(m, L.LIMITS['tmpfs_other']) for m in tm}
          and all(sized[i - 2] == '--size' for i, a in enumerate(sized) if a == '--tmpfs'), L.LIMITS['tmpfs'], got)
    check('U1c idempotent and nothing else changes', L.add_tmpfs_sizes(sized) == sized and
          [a for a in sized if a != '--size' and not a.isdigit()] == [a for a in raw if not a.isdigit()],
          'same argv', len(sized) - len(raw))
    odd = L.add_tmpfs_sizes(['bwrap', '--tmpfs', '/srv', '--', 'sh', '--tmpfs', '/x'])
    check('U1d unknown tmpfs gets tmpfs_other; the command after -- is untouched',
          odd == ['bwrap', '--size', str(L.LIMITS['tmpfs_other']), '--tmpfs', '/srv', '--', 'sh', '--tmpfs', '/x'],
          'sized /srv only', odd)


WRITE = (f'# {MARK}\nimport errno, os\nn = 0\ntry:\n    with open("/tmp/fill", "wb") as f:\n'
         '        for _ in range(32):\n            f.write(b"x" * 16384); f.flush(); os.fsync(f.fileno()); n += 16384\n'
         '    print("wrote", n)\nexcept OSError as e:\n    print(errno.errorcode.get(e.errno, e.errno), n)\n')


def u2_bwrap_tmpfs():
    base = ['/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--new-session', '--ro-bind', '/usr', '/usr',
            '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/bin', '/bin', '--tmpfs', '/tmp', '--',
            PY, '-I', '-c', WRITE]
    r0 = sp.run(base, stdout=sp.PIPE, stderr=sp.PIPE, text=True, timeout=20)
    check('U2a control: an unsized private tmpfs takes 512 KiB (and would take half of RAM)',
          r0.stdout.split() == ['wrote', str(512 * KiB)], 'wrote 524288', (r0.stdout.strip(), r0.stderr[-200:]))
    r1 = sp.run(L.add_tmpfs_sizes(base, {'/tmp': 256 * KiB}), stdout=sp.PIPE, stderr=sp.PIPE, text=True, timeout=20)
    f = r1.stdout.split()
    check('U2b --size 256 KiB: ENOSPC at the cap', len(f) == 2 and f[0] == 'ENOSPC' and int(f[1]) <= 256 * KiB,
          'ENOSPC, <= 262144 written', (r1.stdout.strip(), r1.stderr[-200:]))


def u3_child_limits():
    d = fresh('u3')
    with open(d / 'free', 'wb') as o:
        r0 = sp.run(['/usr/bin/head', '-c', str(MiB), '/dev/zero'], stdout=o)
    with open(d / 'capped', 'wb') as o:
        r1 = sp.run(['/usr/bin/head', '-c', str(MiB), '/dev/zero'], stdout=o,
                    preexec_fn=L.child_limits(fsize=64 * KiB))
    check('U3a control: no file limit', r0.returncode == 0 and (d / 'free').stat().st_size == MiB,
          '1 MiB written', (r0.returncode, (d / 'free').stat().st_size))
    check('U3b fsize 64 KiB: SIGXFSZ at the cap', r1.returncode == -signal.SIGXFSZ and
          (d / 'capped').stat().st_size == 64 * KiB, (-signal.SIGXFSZ, 65536),
          (r1.returncode, (d / 'capped').stat().st_size))
    pre = L.child_limits(oom_score_adj=1000)
    r = sp.run(['/usr/bin/sh', '-c', 'cat /proc/self/oom_score_adj; ulimit -c'], stdout=sp.PIPE, text=True,
               preexec_fn=pre)
    mine = open('/proc/self/oom_score_adj').read().strip()
    check('U3c OOM score raised to 1000, core files off', r.stdout.split() == ['1000', '0'],
          ['1000', '0'], {'child': r.stdout.split(), 'runner': mine})


def u4_pdeathsig():
    res = {}
    for mode in ('0', '1'):
        code = (f'# {MARK}\nimport subprocess, sys, time\nsys.path.insert(0, {str(HERE)!r})\nimport b79limits as L\n'
                f'p = subprocess.Popen(["/usr/bin/sleep", "30"], preexec_fn=L.child_limits() if {mode} else None)\n'
                'print(p.pid, flush=True)\ntime.sleep(30)\n')
        mid = sp.Popen([PY, '-IB', '-c', code], stdout=sp.PIPE, text=True, start_new_session=True)
        kid = int(mid.stdout.readline())
        mid.kill()
        mid.wait()
        time.sleep(0.5)
        res[mode] = alive(kid)
        if alive(kid):
            os.kill(kid, signal.SIGKILL)
    check('U4a control: a child outlives its killed parent', res['0'] is True, 'alive', res['0'])
    check('U4b parent-death signal: the child goes with its parent', res['1'] is False, 'gone', res['1'])


FLOOD = f'# {MARK}\nimport sys\nfor _ in range(64):\n    sys.stdout.buffer.write(b"x" * 65536)\nsys.stdout.flush()\n'


def u5_capture_cap():
    r0 = sp.run([PY, '-I', '-c', FLOOD], stdout=sp.PIPE, stderr=sp.PIPE, timeout=20)
    check('U5a control: subprocess.run keeps everything the child prints', len(r0.stdout) == 4 * MiB,
          4 * MiB, len(r0.stdout))
    r1 = L.bounded_run([PY, '-I', '-c', FLOOD], timeout=20, cap=256 * KiB)
    check('U5b bounded_run: 256 KiB kept, child stopped', r1['status'] == 'output-cap' and
          len(r1['stdout']) == 256 * KiB and r1['rc'] == -signal.SIGKILL, ('output-cap', 262144, -9),
          (r1['status'], len(r1['stdout']), r1['rc'], r1['stdout_bytes']))
    r2 = L.bounded_run([PY, '-I', '-c', 'print("{\\"ok\\": 1}")'], timeout=20)
    check('U5c bounded_run: a normal command is unchanged', r2['status'] == 'ok' and r2['rc'] == 0 and
          json.loads(r2['stdout']) == {'ok': 1}, 'ok, rc 0, the JSON', (r2['status'], r2['rc'], r2['stdout']))


def u6_held_open():
    t = time.monotonic()
    r0 = sp.run(['/usr/bin/sh', '-c', f': {MARK}; /usr/bin/sleep 3 & echo $!'], stdout=sp.PIPE, text=True,
                timeout=20)
    c = time.monotonic() - t
    check('U6a control: subprocess.run waits for a background descendant holding the pipe', c >= 2.5,
          '>= 2.5 s', round(c, 2))
    r1 = L.bounded_run(['/usr/bin/sh', '-c', f': {MARK}; /usr/bin/sleep 30 & echo $!'], timeout=20)
    kid = int(r1['stdout'].split()[0])
    time.sleep(0.2)
    check('U6b bounded_run: returns after the grace and kills the descendant',
          r1['status'] == 'held-open' and r1['wall_s'] < 1.5 and not alive(kid), ('held-open', '< 1.5 s', 'gone'),
          (r1['status'], r1['wall_s'], alive(kid)))


def u7_timeout_group():
    try:
        sp.run(['/usr/bin/sh', '-c', f': {MARK}; /usr/bin/sleep 30 & echo $!; /usr/bin/sleep 30'], stdout=sp.PIPE,
               timeout=0.5)
        leaked = None
    except sp.TimeoutExpired as e:
        pid = int((e.stdout or b'0').split()[0])
        time.sleep(0.2)
        leaked = alive(pid)
        if leaked:
            os.kill(pid, signal.SIGKILL)
    check('U7a control: subprocess.run timeout kills the child only; its descendant lives on', leaked is True,
          'descendant alive', leaked)
    r = L.bounded_run(['/usr/bin/sh', '-c', f': {MARK}; /usr/bin/sleep 30 & echo $!; /usr/bin/sleep 30'],
                      timeout=0.5)
    kid = int(r['stdout'].split()[0])
    time.sleep(0.2)
    check('U7b bounded_run timeout: on time, whole session killed', r['status'] == 'timeout' and
          r['wall_s'] < 1.0 and not alive(kid), ('timeout', '< 1 s', 'gone'), (r['status'], r['wall_s'], alive(kid)))


def u8_read_bounded():
    d = fresh('u8')
    big = d / 'stderr.txt'
    big.write_bytes(b'HEAD-MARK\n' + b'.' * MiB + b'\nTAIL-MARK\n')
    text, info = L.read_bounded(big, 64 * KiB, 64 * KiB)
    check('U8a large file: head and tail kept, middle omitted and flagged', info['truncated'] and
          'HEAD-MARK' in text and 'TAIL-MARK' in text and len(text) < 128 * KiB + 100, 'truncated, both marks',
          (info, len(text)))
    small = d / 'stdout.txt'
    small.write_text('{"a": 1}\n')
    text, info = L.read_bounded(small, 64 * KiB, 64 * KiB)
    check('U8b small file: exact text', text == '{"a": 1}\n' and not info['truncated'], 'exact', (text, info))


def fake_journal(d, n, stops=(), long_line=False, follow=False):
    """A fake journalctl: n JSON lines, some error level, optionally one 200 KiB line, optionally then waits."""
    f = d / 'journalctl'
    f.write_text(
        f'# {MARK}\nimport json, sys, time\nout = sys.stdout\nstops = {list(stops)!r}\n'
        f'for i in range({n}):\n'
        '    m, p = (stops[i % len(stops)], "3") if stops and i % 1000 == 999 else (f"usb 1-1: line {i}", "6")\n'
        '    out.write(json.dumps({"MESSAGE": m, "PRIORITY": p}) + "\\n")\n'
        + ('out.write(\'{"MESSAGE": "\' + "y" * 204800 + \'", "PRIORITY": "6"}\\n\')\n' if long_line else '')
        + 'out.flush()\n' + ('time.sleep(30)\n' if follow else ''))
    return [PY, '-I', str(f)]


def u9_kernel_snapshot():
    d = fresh('u9')
    argv = fake_journal(d, 50_000, stops=['aurora 2302600000.gpu: fake fault'], long_line=True)
    a, e = L.kernel_snapshot(argv=argv, keep=1000, max_line=4096)
    check('U9a fake 50,000-line journal: newest 1000 kept, totals counted, long line cut',
          len(a) == 1000 and a.total == 50_000 and a.truncated and a[-2:] == ['usb 1-1: line 49998', 'aurora 2302600000.gpu: fake fault'] and
          len(e) == 50 and e.total == 50, (1000, 50_000, 50), (len(a), a.total, len(e), e.total, a[-2:]))
    q = qual()
    old_all, old_err = q.kernel_snapshot()
    new_all, new_err = L.kernel_snapshot()
    k = min(len(old_all), len(new_all), 200)
    check('U9b real journal (read only): same lines as qual.kernel_snapshot', new_all[-k:] == old_all[-k:] and
          new_err == old_err and new_all.status == 'ok', 'equal tails', (len(old_all), len(new_all), len(new_err)))


def u10_new_lines():
    q = qual()
    cases = [(['a', 'b'], ['a', 'b', 'c']), (['b', 'a'], ['a', 'b', 'c']), ([], ['x']), (['x', 'y'], ['y', 'z'])]
    same = all(sorted(L.new_lines(a, b)) == sorted(q.new_lines(a, b)) for a, b in cases)
    check('U10a same result as qual.new_lines without repeated lines', same, True, same)
    lines = [f'l{i}' for i in range(30000)]
    a, b = lines[:20000], lines[10000:]           # two newest-N windows of one log
    t = time.monotonic()
    out = L.new_lines(a, b)
    dt_new = time.monotonic() - t
    t = time.monotonic()
    q.new_lines(lines[:2000][::-1], lines[1000:3000])
    dt_old = time.monotonic() - t
    check('U10b windows of 20,000 lines: exact, linear time (qual.new_lines is quadratic)',
          out == lines[20000:] and dt_new < 0.5, 'the 10,000 new lines, < 0.5 s',
          {'new_s': round(dt_new, 3), 'old_s_at_2000_lines': round(dt_old, 3),
           'old_s_at_20000_lines_est': round(dt_old * 100, 1)})
    check('U10c a repeated stop line still counts as new', L.new_lines(['gpu fault', 'z'], ['z', 'gpu fault',
                                                                                          'gpu fault']) ==
          ['gpu fault'], ['gpu fault'], q.new_lines(['gpu fault', 'z'], ['z', 'gpu fault', 'gpu fault']))


def u11_kernel_watch():
    q = qual()
    d = fresh('u11')
    argv = fake_journal(d, 5000, stops=['aurora 2302600000.gpu: fake fault'], long_line=True, follow=True)
    W = L.bounded_kernel_watch(q, dict(L.LIMITS, watch_keep=100, line_bytes=4096), argv=argv)
    w = W().begin()
    t = time.monotonic()
    while w.total < 5000 and time.monotonic() - t < 10:
        time.sleep(0.05)
    jpid = w.proc.pid
    w.close()
    time.sleep(0.2)
    check('U11 KernelWatch: 5000 lines, at most 100 + stop records kept, hit set, journalctl stopped',
          w.total == 5000 and len(w.lines) <= 105 and w.stops == 5 and w.hit and 'fake fault' in w.hit and
          w.dropped == 5000 - len(w.lines) and not alive(jpid), (5000, '<= 105', 5),
          (w.total, len(w.lines), w.stops, w.dropped, w.hit, alive(jpid)))


def u12_tree_limits():
    d = fresh('u12')
    hold = (f'# {MARK}\nimport sys, threading, time\nb = b"\\x01" * (int(sys.argv[1]) << 20)\n'
            'for _ in range(int(sys.argv[2])):\n    threading.Thread(target=time.sleep, args=(5,), daemon=True).start()\n'
            'print("ready", flush=True)\ntime.sleep(5)\n')
    fake_mem = d / 'meminfo'
    fake_mem.write_text('MemTotal: 131072000 kB\nMemAvailable:     1024 kB\n')
    res = {}
    for name, mib, threads, lim, mi in (
            ('control', 1, 2, {}, '/proc/meminfo'),
            ('mem-tree', 48, 2, {'tree_mem': 32 * MiB}, '/proc/meminfo'),
            ('tasks', 1, 30, {'tasks': 16}, '/proc/meminfo'),
            ('mem-low', 1, 2, {}, str(fake_mem))):
        p = sp.Popen([PY, '-I', '-c', hold, str(mib), str(threads)], stdout=sp.PIPE, text=True)
        p.stdout.readline()
        tl = L.TreeLimits(dict(L.LIMITS, **lim), meminfo_path=mi)
        res[name] = tl.check(p.pid)[0]
        p.kill()
        p.wait()
    check('U12 tree limits: control passes, each limit names its reason',
          res == {'control': None, 'mem-tree': 'mem-tree', 'tasks': 'tasks', 'mem-low': 'mem-low'},
          {'control': None, 'mem-tree': 'mem-tree', 'tasks': 'tasks', 'mem-low': 'mem-low'}, res)


def png_bytes(w, h, raw=None):
    def chunk(k, b):
        return struct.pack('>I', len(b)) + k + b + struct.pack('>I', zlib.crc32(k + b))
    raw = raw if raw is not None else b''.join(b'\0' + bytes(range(4 * w)) for _ in range(h))
    return (L.PNG_SIG + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def u13_png():
    q = qual()
    q.lab_path()
    import png
    d = fresh('u13')
    ok = d / 'ok.png'
    ok.write_bytes(png_bytes(4, 4))
    calls = []

    def boom(path):
        calls.append(path)
        raise AssertionError('the decoder must not run')
    g = L.guarded_png_read(png.read)
    check('U13a small valid PNG: same pixels as png.read', g(ok)[:3] == png.read(ok)[:3], 'equal', g(ok)[:2])
    bomb = d / 'dims.png'
    bomb.write_bytes(png_bytes(60000, 60000, raw=b'\0' * 64))
    bomb2 = d / 'zlib.png'
    bomb2.write_bytes(png_bytes(16, 16, raw=b'\0' * (8 * MiB)))
    out = {}
    for name, p in (('dims', bomb), ('zlib', bomb2)):
        try:
            L.guarded_png_read(boom)(p)
            out[name] = 'decoded'
        except ValueError as e:
            out[name] = str(e)[:60]
    check('U13b 60000x60000 header and an 8 MiB zlib stream for 16x16: refused before decoding',
          not calls and 'decodes to' in out['dims'] and 'inflates beyond' in out['zlib'],
          'both refused, decoder not called', {'files': [bomb.stat().st_size, bomb2.stat().st_size], **out})


def u14_preflight_sweep():
    d = fresh('u14')
    shm = d / 'shm'
    (shm / 'b79g-old').mkdir(parents=True)
    (shm / 'b79g-old' / 'a').write_bytes(b'x' * 8192)
    (shm / 'b79g-new').mkdir()
    (shm / 'other-old').mkdir()
    keep = d / 'target'
    keep.mkdir()
    (keep / 'precious').write_text('keep')
    os.symlink(keep, shm / 'b79g-link')
    old = time.time() - 7200
    for n in ('b79g-old', 'other-old'):
        os.utime(shm / n, (old, old))
    os.utime(shm / 'b79g-link', (old, old), follow_symlinks=False)
    own = L.own_scratch(str(shm))
    dry = L.sweep_stale(str(shm), older_s=3600, apply=False)
    dry_left = sorted(os.listdir(shm))
    gone = L.sweep_stale(str(shm), older_s=3600)
    (shm / 'b79g-new' / 'b').write_bytes(b'x' * 8192)
    check('U14a sweep: dry run removes nothing; then only our own old entries, links not followed',
          dry == gone and dry_left == ['b79g-link', 'b79g-new', 'b79g-old', 'other-old'] and
          gone == ['b79g-link', 'b79g-old'] and
          sorted(os.listdir(shm)) == ['b79g-new', 'other-old'] and (keep / 'precious').read_text() == 'keep' and
          own >= 4096, ['b79g-link', 'b79g-old'], {'gone': gone, 'left': sorted(os.listdir(shm)), 'own': own})
    fake_mem = d / 'meminfo'
    fake_mem.write_text('MemAvailable:     1024 kB\n')
    bad = L.preflight(str(d), dict(L.LIMITS, evidence_free=1 << 60, shm_own=1024), meminfo_path=str(fake_mem),
                      shm=str(shm))
    check('U14b preflight refuses: no space, low memory, scratch left over', len(bad['problems']) == 3, 3,
          bad['problems'])
    real = L.preflight(str(ROOT / 'evidence'))
    check('U14c preflight on this machine now', not real['problems'], 'no problems', real)


# ------------------------------------------------------------------------------------------- end to end
def e2e():
    """gfx.trial(soft=True): the lab's real bwrap sandbox without the render node, with b79limits installed; the
    sensors and kernel-line reads are stubbed (no SMC or journal reads). Fakes are python3 or head."""
    q = qual()
    gfx = q.lab()
    G = q._LAB['Guard']
    saved = (gfx.sense, gfx.kernel_gpu_lines, G.soft, G.kernel, G.deadline)
    gfx.sense = lambda: dict(t=time.monotonic(), W=0.0, C=40.0, ac=1, rpm=None, busy_ns=None, pstate=None,
                             charge_A=None)
    gfx.kernel_gpu_lines = lambda: []
    G.soft, G.kernel, G.deadline = True, None, None
    base = SCR / 'e2e'

    def run(name, code, lim=None, argv=None, timeout=15):
        L.uninstall()
        L.install(q, dict(lim or {}))
        out = fresh(f'e2e/{name}')
        a = argv or [PY, '-I', '-c', f'# {MARK}\n' + code]
        res = gfx.trial(out, a, {}, home=out / 'home', timeout=timeout, uses=(), soft=True)
        rows = [json.loads(x) for x in (out / 'sensors.jsonl').read_text().splitlines()]
        lim_rows = [r['limits'] for r in rows if 'limits' in r]
        return res, out, (lim_rows[-1] if lim_rows else {})
    try:
        r, out, lim = run('control', 'import time\nb = b"\\x01" * (1 << 20)\ntime.sleep(1.5)\nprint("done")')
        check('E1 control: sandboxed fake under the default limits', r['status'] == 'ok' and r['rc'] == 0 and
              (out / 'stdout.txt').read_text().strip() == 'done', 'ok', (r['status'], r['rc'], lim))
        r, out, lim = run('mem-tree', 'import time\nb = b"\\x01" * (96 << 20)\ntime.sleep(10)',
                          {'tree_mem': 64 * MiB})
        check('E2 96 MiB in the sandbox, tree_mem 64 MiB: safety stop', r['status'] == 'guard:mem-tree' and
              r['wall_s'] < 3 and q.safety_kind(r) == 'mem-tree', ('guard:mem-tree', '< 3 s'),
              (r['status'], r['wall_s'], lim))
        r, out, lim = run('tmpfs-cap', WRITE.split('\n', 1)[1], {'tmpfs': dict(L.LIMITS['tmpfs'], **{'/tmp': 256 * KiB})})
        f = (out / 'stdout.txt').read_text().split()
        check('E3 sandbox /tmp sized 256 KiB: ENOSPC inside, run itself ok', r['status'] == 'ok' and
              f[:1] == ['ENOSPC'] and int(f[1]) <= 256 * KiB, 'ENOSPC', (r['status'], f))
        r, out, lim = run('tmpfs-seen', 'import time\nopen("/tmp/x", "wb").write(b"x" * (192 << 10))\n'
                          'time.sleep(1.5)')
        check('E4 the guard sees the private tmpfs (192 KiB written)', r['status'] == 'ok' and
              lim.get('tmpfs_kib', 0) >= 192, '>= 192 KiB', lim)
        r, out, lim = run('fsize', None, {'fsize': 256 * KiB}, argv=['/usr/bin/head', '-c', str(MiB), '/dev/zero'])
        size = (out / 'stdout.txt').stat().st_size
        check('E5 client output 1 MiB, fsize 256 KiB: stdout.txt stops at the cap, writer killed',
              size == 256 * KiB and r['rc'] in (128 + signal.SIGXFSZ, -signal.SIGXFSZ), (262144, 153),
              (size, r['rc'], r['status']))
        r, out, lim = run('tasks', 'import threading, time\nfor _ in range(40):\n'
                          '    threading.Thread(target=time.sleep, args=(10,), daemon=True).start()\ntime.sleep(10)',
                          {'tasks': 24})
        check('E6 40 threads, tasks 24: safety stop', r['status'] == 'guard:tasks' and r['wall_s'] < 3,
              ('guard:tasks', '< 3 s'), (r['status'], r['wall_s'], lim))
        r, out, lim = run('mem-low', 'import time\ntime.sleep(10)', {'mem_floor': 1 << 60})
        check('E7 MemAvailable under the floor: safety stop', r['status'] == 'guard:mem-low' and r['wall_s'] < 3,
              ('guard:mem-low', '< 3 s'), (r['status'], r['wall_s']))
        r, out, lim = run('oom', 'print(open("/proc/self/oom_score_adj").read().strip())')
        check('E8 the sandboxed client is the first OOM victim', (out / 'stdout.txt').read_text().strip() == '1000',
              '1000', (out / 'stdout.txt').read_text().strip())
    finally:
        L.uninstall()
        gfx.sense, gfx.kernel_gpu_lines, G.soft, G.kernel, G.deadline = saved
    time.sleep(0.3)
    left = leftovers()
    check('E9 no fake process left after the end-to-end cases', not left, [], left)
    return base


def i1_install():
    q = qual()
    gfx = q.lab()
    import png
    before = (gfx.sandbox, gfx._no_core, gfx.Sampler, png.read, q.new_lines, q.kernel_snapshot, q.KernelWatch,
              q.wait_ready)
    L.install(q)
    L.install(q)
    during = (gfx.sandbox, gfx._no_core, gfx.Sampler, png.read, q.new_lines, q.kernel_snapshot, q.KernelWatch,
              q.wait_ready)
    wrapped_once = gfx.sandbox.__wrapped__ is before[0] and issubclass(gfx.Sampler, before[2])
    L.uninstall()
    after = (gfx.sandbox, gfx._no_core, gfx.Sampler, png.read, q.new_lines, q.kernel_snapshot, q.KernelWatch,
             q.wait_ready)
    check('I1 install replaces 8 hooks once; uninstall restores every original',
          all(a is not b for a, b in zip(before, during)) and wrapped_once and
          all(a is b for a, b in zip(before, after)), 'replaced, then restored',
          {'replaced': sum(a is not b for a, b in zip(before, during)),
           'restored': sum(a is b for a, b in zip(before, after))})


def u15_leftovers():
    fake_p = sp.Popen(['/usr/bin/sh', '-c', f': {MARK}; /usr/bin/sleep 5; :'])   # trailing ':' keeps sh
    other = sp.Popen(['/usr/bin/sh', '-c', f'/usr/bin/sleep 5; echo {MARK}'])   # merely mentions the marker
    time.sleep(0.2)
    found = leftovers()
    for p in (fake_p, other):
        p.kill()
        p.wait()
    check('U15 leftover detection: a fake is found, a shell that only mentions the marker is not',
          fake_p.pid in found and other.pid not in found, 'fake only', {'fake': fake_p.pid in found,
                                                                        'other': other.pid in found})


CASES = {'U1': u1_tmpfs_sizes, 'U2': u2_bwrap_tmpfs, 'U3': u3_child_limits, 'U4': u4_pdeathsig,
         'U5': u5_capture_cap, 'U6': u6_held_open, 'U7': u7_timeout_group, 'U8': u8_read_bounded,
         'U9': u9_kernel_snapshot, 'U10': u10_new_lines, 'U11': u11_kernel_watch, 'U12': u12_tree_limits,
         'U13': u13_png, 'U14': u14_preflight_sweep, 'U15': u15_leftovers, 'I1': i1_install, 'E': e2e}


def main(argv):
    only = set(argv[argv.index('--only') + 1].split(',')) if '--only' in argv else None
    t0 = time.monotonic()
    SCR.mkdir(exist_ok=True)
    for k, fn in CASES.items():
        if only and k not in only:
            continue
        try:
            fn()
        except Exception as e:                  # a broken case is a failure, never a skip
            import traceback
            traceback.print_exc()
            check(f'{k} raised', False, 'no exception', f'{type(e).__name__}: {e}'[:300])
    for p in leftovers():          # only fakes (see leftovers); reported by E9 before this cleanup
        try:
            os.kill(p, signal.SIGKILL)
        except OSError:
            pass
    bad = [r['name'] for r in ROWS if not r['ok']]
    summary = {'schema': 1, 'passed': len(ROWS) - len(bad), 'total': len(ROWS), 'failed': bad,
               'elapsed_s': round(time.monotonic() - t0, 1), 'release': os.uname().release,
               'module_sha256': L.__dict__.get('__file__') and __import__('hashlib').sha256(
                   Path(L.__file__).read_bytes()).hexdigest(), 'cases': ROWS}
    if '--json' in argv:
        Path(argv[argv.index('--json') + 1]).write_text(json.dumps(summary, indent=1, default=str))
    print(f'{summary["passed"]}/{summary["total"]} as expected in {summary["elapsed_s"]} s')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
