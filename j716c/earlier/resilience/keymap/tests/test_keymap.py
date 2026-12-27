#!/usr/bin/python3 -IB
"""Source tests for the experimental keymap SIGBUS fix (patches/*.patch against Hyprland v0.56.2).

Nothing is compiled or launched. The real function bodies are cut from the read-only lab sources (baseline) and
from the same sources with the patches applied in memory (patched), then run by a small C++-subset interpreter
(cxxsub.py) against synthetic syscalls (fakes.py): a page-granular tmpfs that can be full, pwrite with EINTR,
short-write, zero, over-report and errno injection, shared mappings that raise SIGBUS, and a libwayland-like
client that is disconnected by an event with an invalid fd.

Contract tests run on both variants. Those marked baseline_fails_with(...) are expected failures on the baseline
and only count as such when the baseline fails with that kind (SigBus or a failed assertion); any other baseline
error turns into an unexpected success and fails the run. Everything else must pass on both.

Run from anywhere as one low-priority process:  nice -n 19 python3 -IB tests/test_keymap.py
"""
import functools
import hashlib
import math
import re
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
HERE = TESTS.parent
sys.path[:0] = [str(TESTS), str(HERE / 'tools')]

import cxxsub  # noqa: E402
import make_patches  # noqa: E402
import udiff  # noqa: E402
from fakes import (EBADF, EIO, ENOMEM, ENOSPC, ENOTTY, FD, FD_CLOEXEC, PAGE, WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1,  # noqa: E402
                   CPtr, Grab, SeatKeyboard, SigBus, World, make_keymap)

LAB = HERE.parents[1] / 'cutout/lab/hypr'
PATCHES = sorted((HERE / 'patches').glob('*.patch'))
HPP, MISC, IME, KBD, SEAT = ('src/helpers/MiscFunctions.hpp', World.MISC, World.IME, World.KBD, World.SEAT)
FILES = (HPP, MISC, IME, KBD, SEAT)
BASELINE = {p: (LAB / p).read_text() for p in FILES}


def patched_sources():
    out = dict(BASELINE)
    for p in PATCHES:
        out.update(udiff.apply(p.read_text(), out))
    return out


PATCHED = patched_sources()
SOURCES = {'baseline': BASELINE, 'patched': PATCHED}
INCIDENT_LEN = 49151          # keymap length of the incident: a 49,152-byte file and mapping
SIZES = (0, 1, 4095, 4096, 4097, INCIDENT_LEN)
WRONG_FAILURES = []


def body(source, signature):
    return cxxsub.extract(source, signature)[1]


# ------------------------------------------------------------------------------------------ variant machinery
def baseline_fails_with(*kinds):
    def mark(fn):
        fn.baseline_fails_with = kinds
        return fn
    return mark


def variants(contract):
    """A baseline and a patched TestCase from a contract mixin."""
    def only(kinds, fn):
        @functools.wraps(fn)
        def wrapper(self):
            try:
                fn(self)
            except kinds:
                raise
            except Exception as exc:  # the baseline failed, but not in the expected way
                WRONG_FAILURES.append(f'{self.id()}: {type(exc).__name__}: {exc}')
        return wrapper

    base = {'VARIANT': 'baseline'}
    for name in dir(contract):
        kinds = getattr(getattr(contract, name), 'baseline_fails_with', None)
        if name.startswith('test') and kinds:
            base[name] = unittest.expectedFailure(only(kinds, getattr(contract, name)))
    return (type(f'{contract.__name__}_baseline', (contract, unittest.TestCase), base),
            type(f'{contract.__name__}_patched', (contract, unittest.TestCase), {'VARIANT': 'patched'}))


class Common:
    VARIANT = None

    def setUp(self):
        self.fresh()

    def fresh(self, pages=64):
        self.w = World(SOURCES[self.VARIANT], pages)
        self.k = self.w.kernel
        self.res = self.w.resource()

    def assert_clean(self, keymap_pages=0):
        """No compositor descriptor or mapping left, and no keymap pages beyond what the client holds."""
        self.assertEqual(self.k.compositor_fds(), {})
        self.assertEqual(self.k.mappings, [])
        self.assertEqual(self.k.keymap_pages(self.w.client), keymap_pages)

    def ready_v1_fd(self, kb):
        """Give the keyboard a read-only V1 keymap fd with the keymap and NUL, as a working updateKeymapFD does."""
        rw, ro = FD(self.k), FD(self.k)
        text = kb.m_xkbKeymapV1String.buf
        self.assertTrue(self.k.allocateSHMFilePair(len(text), rw, ro))
        self.k.fds[rw.get()].inode.write(0, text)
        rw.reset()
        kb.m_xkbKeymapV1FD.assign_from(ro)


# ------------------------------------------------------------------------------------------ input-method grab
class GrabContract(Common):
    def fresh(self, pages=64):
        super().fresh(pages)
        self.grab = Grab(self.res)

    def send(self, kb):
        self.w.sendKeyboardData(kb, this=self.grab)

    def assert_delivered(self, kb, events=None):
        text = kb.m_xkbKeymapV1String.buf
        expected = [('keymap', WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1, text, len(text), len(text)),
                    ('modifiers', 1, 2, 16, 0), ('repeat_info', 25, 600)]
        self.assertEqual(self.res.events if events is None else events, expected)
        self.assertIsNone(self.w.client.disconnected)
        self.assertIs(self.grab.m_lastKeyboard, kb)
        self.assertEqual(self.k.compositor_fds(), {})
        self.assertEqual(self.k.mappings, [])

    def assert_nothing_sent(self, kb):
        self.assertEqual(self.res.events, [])
        self.assertIsNone(self.w.client.disconnected)
        self.assertIsNot(self.grab.m_lastKeyboard, kb)
        self.assert_clean()

    def test_success_delivers_keymap_and_nul_mods_and_repeat_info(self):
        for length in SIZES:
            with self.subTest(length=length):
                self.fresh()
                kb = self.w.keyboard(make_keymap(length))
                self.send(kb)
                self.assert_delivered(kb)
                self.assertEqual(self.w.log.lines, [])

    def test_same_keyboard_is_sent_once(self):
        kb = self.w.keyboard(make_keymap(5000))
        self.send(kb)
        self.send(kb)
        self.assert_delivered(kb)

    def test_another_keyboard_is_sent(self):
        a, b = self.w.keyboard(make_keymap(5000)), self.w.keyboard(make_keymap(7000, seed=1))
        self.send(a)
        self.send(b)
        self.assertEqual(len(self.res.events), 6)
        self.assert_delivered(b, self.res.events[3:])

    def test_eintr_and_short_writes_still_deliver_intact(self):
        self.k.pwrite_script = ['EINTR', ('cap', 1), 'EINTR', 'EINTR', ('cap', 4095), ('cap', 7)]
        self.k.pwrite_cap = 4096
        kb = self.w.keyboard(make_keymap(INCIDENT_LEN))
        self.send(kb)
        self.assert_delivered(kb)
        if self.w.has_helper:
            writes = [c for c in self.k.calls if c[0] == 'pwrite']
            # 3 EINTR, 3 capped writes (1, 4095, 7 bytes), then 4096-byte writes for the rest
            self.assertEqual(len(writes), 6 + math.ceil((INCIDENT_LEN + 1 - 1 - 4095 - 7) / 4096))
            progress = [0, 1, 0, 0, 4095, 7] + [4096] * (len(writes) - 6)
            done = 0
            for (_, _, n, off), step in zip(writes, progress):
                self.assertEqual((off, n), (done, INCIDENT_LEN + 1 - done))
                done += min(step, n)
            self.assertEqual(done, INCIDENT_LEN + 1)

    def test_allocation_failure_sends_nothing(self):
        self.k.fail_alloc = True
        kb = self.w.keyboard(make_keymap(100))
        self.send(kb)
        self.assertEqual(self.res.events, [])
        self.assertIsNone(self.w.client.disconnected)
        self.assertEqual(self.w.log.errors(), ['Failed to create a keymap file for keyboard grab'])

    @baseline_fails_with(SigBus)
    def test_full_tmpfs_no_crash_nothing_sent_fd_closed(self):
        self.k.fill(0)
        kb = self.w.keyboard(make_keymap(INCIDENT_LEN))
        self.send(kb)
        self.assert_nothing_sent(kb)
        self.assertEqual(self.w.log.errors(), ['Failed to write a keymap file for keyboard grab: No space left on device'])

    @baseline_fails_with(SigBus)
    def test_partly_full_tmpfs_no_crash_nothing_sent_pages_freed(self):
        for free in (1, 5, 11):  # no subTest here: it would hide the baseline failure kind
            self.fresh()
            self.k.fill(free)
            kb = self.w.keyboard(make_keymap(INCIDENT_LEN))
            self.send(kb)
            self.assert_nothing_sent(kb)
            self.assertEqual(self.k.fs.capacity - self.k.fs.used, free)

    @baseline_fails_with(SigBus)
    def test_retry_after_space_is_freed(self):
        self.k.fill(0)
        kb = self.w.keyboard(make_keymap(INCIDENT_LEN))
        self.send(kb)
        self.assert_nothing_sent(kb)
        self.k.unfill()
        self.send(kb)
        self.assert_delivered(kb)

    @baseline_fails_with(AssertionError)
    def test_retry_after_transient_failure(self):
        # The first mmap (baseline) or pwrite (patched) fails with ENOMEM; the baseline has already remembered
        # the keyboard, so it never sends this keyboard's keymap.
        self.k.fail_write_path = {1: ENOMEM}
        kb = self.w.keyboard(make_keymap(3000))
        self.send(kb)
        self.assertEqual(self.res.events, [])
        self.assertEqual(len(self.w.log.errors()), 1)
        self.send(kb)
        self.assert_delivered(kb)


GrabBaseline, GrabPatched = variants(GrabContract)


# ------------------------------------------------------------------------------------------ IKeyboard::updateKeymapFD
class KeyboardContract(Common):
    def update(self, kb):
        self.w.updateKeymapFD(this=kb)

    def assert_keymap_fds(self, kb, v2, v1):
        for fd, text in ((kb.m_xkbKeymapFD, v2), (kb.m_xkbKeymapV1FD, v1)):
            self.assertTrue(fd.isValid())
            self.assertFalse(fd.writable())
            self.assertEqual(fd.getFlags() & FD_CLOEXEC, FD_CLOEXEC)
            self.assertEqual(fd.contents(), (text.encode() + b'\0', len(text) + 1))
        self.assertEqual(kb.m_xkbKeymapString, v2)
        self.assertEqual(kb.m_xkbKeymapV1String, v1)
        self.assertEqual(set(self.k.compositor_fds()), {kb.m_xkbKeymapFD.get(), kb.m_xkbKeymapV1FD.get()})
        self.assertEqual(self.k.mappings, [])

    def assert_no_keymap_fds(self, kb):
        self.assertFalse(kb.m_xkbKeymapFD.isValid())
        self.assertFalse(kb.m_xkbKeymapV1FD.isValid())
        self.assert_clean()

    def test_success_keeps_read_only_cloexec_fds_with_nul(self):
        for v2_len, v1_len in ((0, 0), (1, 4096), (4095, 4097), (12000, INCIDENT_LEN)):
            with self.subTest(v2=v2_len, v1=v1_len):
                self.fresh()
                v2, v1 = make_keymap(v2_len, 2), make_keymap(v1_len, 1)
                kb = self.w.keyboard(v1, v2)
                self.update(kb)
                self.assert_keymap_fds(kb, v2, v1)
                self.assertEqual(self.w.log.errors(), [])

    def test_update_replaces_previous_fds(self):
        kb = self.w.keyboard(make_keymap(3000, 1), make_keymap(3500, 2))
        self.update(kb)
        kb.m_xkbKeymap.v1, kb.m_xkbKeymap.v2 = make_keymap(8000, 3), make_keymap(9000, 4)
        self.update(kb)
        self.assert_keymap_fds(kb, make_keymap(9000, 4), make_keymap(8000, 3))

    def test_allocation_failure_keeps_no_fds(self):
        kb = self.w.keyboard(make_keymap(3000))
        self.update(kb)
        self.k.fail_alloc = True
        self.update(kb)
        self.assert_no_keymap_fds(kb)

    @baseline_fails_with(SigBus)
    def test_full_tmpfs_no_crash_no_fds(self):
        self.k.fill(0)
        kb = self.w.keyboard(make_keymap(INCIDENT_LEN, 1), make_keymap(30000, 2))
        self.update(kb)
        self.assert_no_keymap_fds(kb)
        self.assertEqual(self.w.log.errors(), ['IKeyboard: failed to write the keymap shm files: No space left on device'])

    @baseline_fails_with(SigBus)
    def test_space_for_the_first_keymap_only(self):
        v2 = make_keymap(3 * PAGE - 1, 2)  # exactly 3 pages with the NUL
        self.k.fill(3 + 2)
        kb = self.w.keyboard(make_keymap(INCIDENT_LEN, 1), v2)
        self.update(kb)
        self.assert_no_keymap_fds(kb)
        self.assertEqual(self.k.fs.capacity - self.k.fs.used, 5)

    @baseline_fails_with(AssertionError)
    def test_second_write_path_failure_leaks_nothing(self):
        # Baseline: the second mmap fails and the first mapping is never unmapped.
        self.k.fail_write_path = {2: ENOMEM}
        kb = self.w.keyboard(make_keymap(5000, 1), make_keymap(6000, 2))
        self.update(kb)
        self.assert_no_keymap_fds(kb)

    @baseline_fails_with(SigBus)
    def test_works_again_after_space_is_freed(self):
        self.k.fill(0)
        kb = self.w.keyboard(make_keymap(INCIDENT_LEN, 1), make_keymap(30000, 2))
        self.update(kb)
        self.k.unfill()
        self.update(kb)
        self.assert_keymap_fds(kb, make_keymap(30000, 2), make_keymap(INCIDENT_LEN, 1))


KeyboardBaseline, KeyboardPatched = variants(KeyboardContract)


# ------------------------------------------------------------------------------------------ CWLKeyboardResource::sendKeymap
class SeatContract(Common):
    def fresh(self, pages=64):
        super().fresh(pages)
        self.seat = SeatKeyboard(self.res)

    def send(self, kb):
        self.w.sendKeymap(kb, this=self.seat)

    def keymap_event(self, kb):
        text = kb.m_xkbKeymapV1String.buf
        return ('keymap', WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1, text, len(text), len(text))

    def test_valid_keymap_is_sent_once(self):
        kb = self.w.keyboard(make_keymap(INCIDENT_LEN))
        self.ready_v1_fd(kb)
        self.send(kb)
        self.send(kb)
        self.assertEqual(self.res.events, [self.keymap_event(kb)])
        self.assertEqual(self.seat.m_lastKeymap, kb.m_xkbKeymapV1String.s)
        self.assertIsNone(self.w.client.disconnected)
        self.assertTrue(kb.m_xkbKeymapV1FD.isValid())

    def test_no_keyboard_or_no_keyboard_capability_sends_nothing(self):
        self.send(None)
        self.w.env.globals['PROTO::seat'].m_currentCaps = 0
        kb = self.w.keyboard(make_keymap(100))
        self.ready_v1_fd(kb)
        self.send(kb)
        self.assertEqual(self.res.events, [])
        self.assertIsNone(self.w.client.disconnected)

    @baseline_fails_with(AssertionError)
    def test_missing_keymap_fd_does_not_disconnect_the_client(self):
        kb = self.w.keyboard(make_keymap(4000))
        self.send(kb)
        self.assertIsNone(self.w.client.disconnected)
        self.assertEqual(self.res.events, [])
        self.assertEqual(self.seat.m_lastKeymap, '<none>')
        self.assertEqual(len(self.w.log.errors()), 1)

    @baseline_fails_with(AssertionError)
    def test_keymap_is_sent_once_its_fd_exists(self):
        kb = self.w.keyboard(make_keymap(4000))
        self.send(kb)
        self.ready_v1_fd(kb)
        self.send(kb)
        self.assertIsNone(self.w.client.disconnected)
        self.assertEqual(self.res.events, [self.keymap_event(kb)])


SeatBaseline, SeatPatched = variants(SeatContract)


# ------------------------------------------------------------------------------------------ keyboard update, then seat
class EndToEndContract(Common):
    def fresh(self, pages=64):
        super().fresh(pages)
        self.seat = SeatKeyboard(self.res)

    def cycle(self, kb):
        self.w.updateKeymapFD(this=kb)
        self.w.sendKeymap(kb, this=self.seat)

    def assert_delivered_once(self, kb):
        text = kb.m_xkbKeymapV1String.buf
        self.assertEqual(self.res.events, [('keymap', WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1, text, len(text), len(text))])
        self.assertIsNone(self.w.client.disconnected)

    def test_normal_update_is_delivered(self):
        kb = self.w.keyboard(make_keymap(INCIDENT_LEN, 1), make_keymap(30000, 2))
        self.cycle(kb)
        self.assert_delivered_once(kb)

    @baseline_fails_with(SigBus)
    def test_full_tmpfs_client_stays_and_gets_the_keymap_later(self):
        self.k.fill(0)
        kb = self.w.keyboard(make_keymap(INCIDENT_LEN, 1), make_keymap(30000, 2))
        self.cycle(kb)
        self.assertEqual(self.res.events, [])
        self.assertIsNone(self.w.client.disconnected)
        self.k.unfill()
        self.cycle(kb)
        self.assert_delivered_once(kb)

    @baseline_fails_with(AssertionError)
    def test_write_path_failure_client_stays_and_gets_the_keymap_later(self):
        # Baseline: a failed mmap leaves fd -1, sendKeymap sends it and libwayland disconnects the client.
        self.k.fail_write_path = {1: ENOMEM}
        kb = self.w.keyboard(make_keymap(5000, 1), make_keymap(6000, 2))
        self.cycle(kb)
        self.assertIsNone(self.w.client.disconnected)
        self.cycle(kb)
        self.assert_delivered_once(kb)


EndToEndBaseline, EndToEndPatched = variants(EndToEndContract)


# ------------------------------------------------------------------------------------------ the incident
class IncidentRepro(unittest.TestCase):
    SRC = 'patched'

    def test_baseline_faults_at_the_first_byte_of_a_49152_byte_mapping(self):
        w = World(BASELINE)
        w.kernel.fill(0)
        grab, kb = Grab(w.resource()), w.keyboard(make_keymap(INCIDENT_LEN))
        with self.assertRaises(SigBus) as cm:
            w.sendKeyboardData(kb, this=grab)
        self.assertEqual((cm.exception.offset, cm.exception.length), (0, 49152))
        self.assertEqual([c[0] for c in w.kernel.calls], ['allocateSHMFile', 'mmap', 'memcpy'])
        self.assertEqual(w.kernel.calls[1][2], 49152)

    def test_patched_same_state_returns_enospc_and_sends_nothing(self):
        w = World(SOURCES[self.SRC])
        w.kernel.fill(0)
        res = w.resource()
        grab, kb = Grab(res), w.keyboard(make_keymap(INCIDENT_LEN))
        w.sendKeyboardData(kb, this=grab)
        self.assertEqual(res.events, [])
        self.assertEqual([c[0] for c in w.kernel.calls], ['allocateSHMFile', 'pwrite'])
        self.assertEqual(w.kernel.calls[1][2:], (49152, 0))

    def test_baseline_keyboard_update_faults_too(self):
        w = World(BASELINE)
        w.kernel.fill(0)
        with self.assertRaises(SigBus):
            w.updateKeymapFD(this=w.keyboard(make_keymap(INCIDENT_LEN)))


# ------------------------------------------------------------------------------------------ success equivalence
class SuccessEquivalence(unittest.TestCase):
    """On success the patched code must look the same as the baseline from the outside."""
    SRC = 'patched'

    def grab_outcome(self, sources, length, **inject):
        w = World(sources)
        for k, v in inject.items():
            setattr(w.kernel, k, v)
        res = w.resource()
        grab, kb = Grab(res), w.keyboard(make_keymap(length))
        w.sendKeyboardData(kb, this=grab)
        return res.events, grab.m_lastKeyboard is kb, w.kernel.compositor_fds(), w.kernel.mappings, w.log.lines

    def keyboard_outcome(self, sources, v1_len, v2_len):
        w = World(sources)
        kb = w.keyboard(make_keymap(v1_len, 1), make_keymap(v2_len, 2))
        w.updateKeymapFD(this=kb)
        fds = [(fd.get(), fd.contents(), fd.writable(), fd.getFlags()) for fd in (kb.m_xkbKeymapFD, kb.m_xkbKeymapV1FD)]
        return fds, sorted(w.kernel.compositor_fds()), w.kernel.mappings, w.log.lines, kb.m_xkbKeymapV1String.s

    def test_grab(self):
        for length in SIZES:
            with self.subTest(length=length):
                self.assertEqual(self.grab_outcome(BASELINE, length), self.grab_outcome(SOURCES[self.SRC], length))
        self.assertEqual(self.grab_outcome(BASELINE, INCIDENT_LEN),
                         self.grab_outcome(SOURCES[self.SRC], INCIDENT_LEN, pwrite_script=['EINTR', ('cap', 9)],
                                           pwrite_cap=4096))

    def test_keyboard(self):
        for v1_len, v2_len in ((0, 0), (4096, 1), (INCIDENT_LEN, 30000)):
            with self.subTest(v1=v1_len, v2=v2_len):
                self.assertEqual(self.keyboard_outcome(BASELINE, v1_len, v2_len),
                                 self.keyboard_outcome(SOURCES[self.SRC], v1_len, v2_len))

    def test_page_use_differs_only_by_the_nul_page(self):
        # The baseline leaves the NUL to the zero-filled hole; the patch writes it. When the keymap length is a
        # multiple of the page size, that allocates one more tmpfs page. Nothing a client can see differs.
        for length in SIZES:
            used = {}
            for name in ('baseline', self.SRC):
                w = World(SOURCES[name])
                grab, kb = Grab(w.resource()), w.keyboard(make_keymap(length))
                w.sendKeyboardData(kb, this=grab)
                kb2 = w.keyboard(make_keymap(length, 1), make_keymap(length + 1, 2))
                w.updateKeymapFD(this=kb2)
                held = w.kernel.keymap_pages(w.client)  # pages of the keyboard's own keymap files
                used[name] = (w.kernel.fs.used - held, held)  # (grab keymap held by the client, keyboard)
            extra = 1 if length % PAGE == 0 else 0
            extra_v2 = 1 if (length + 1) % PAGE == 0 else 0
            self.assertEqual(used[self.SRC][0] - used['baseline'][0], extra, length)
            self.assertEqual(used[self.SRC][1] - used['baseline'][1], extra + extra_v2, length)


# ------------------------------------------------------------------------------------------ writeSHMFile
class WriteSHMFileTest(unittest.TestCase):
    LEN = 10000
    SRC = 'patched'

    def setUp(self):
        self.w = World(SOURCES[self.SRC])
        self.k = self.w.kernel
        self.write = self.w.env.globals['writeSHMFile']

    def run_write(self, length=LEN, fd=None, start_errno=0):
        self.data = bytes((i * 7 + 3) % 251 for i in range(length))
        self.fd = self.k.allocateSHMFile(length) if fd is None else fd
        self.k.calls.clear()
        self.w.env.errno = start_errno
        return self.write(self.fd.get(), CPtr(self.data), length)

    def writes(self):
        return [c for c in self.k.calls if c[0] == 'pwrite']

    def assert_written(self, length=LEN):
        self.assertEqual(self.fd.contents(), (self.data, length))

    def assert_bounded(self, length=LEN):
        for _, _, n, off in self.writes():
            self.assertGreater(n, 0)
            self.assertLessEqual(off + n, length)
        self.assertEqual(self.k.fds[self.fd.get()].inode.size, length)

    def test_single_write(self):
        self.assertTrue(self.run_write())
        self.assertEqual(self.writes(), [('pwrite', self.fd.get(), self.LEN, 0)])
        self.assert_written()

    def test_zero_length_writes_nothing(self):
        self.assertTrue(self.run_write(0))
        self.assertEqual(self.writes(), [])

    def test_retries_eintr(self):
        self.k.pwrite_script = ['EINTR'] * 3
        self.assertTrue(self.run_write())
        self.assertEqual([c[3] for c in self.writes()], [0, 0, 0, 0])
        self.assert_written()

    def test_eintr_storm_ends_when_the_signal_stops(self):
        self.k.pwrite_script = ['EINTR'] * 1000
        self.assertTrue(self.run_write())
        self.assertEqual(len(self.writes()), 1001)
        self.assert_written()

    def test_short_writes_continue_where_they_stopped(self):
        for cap, length in ((1, 300), (7, self.LEN), (4095, self.LEN), (4096, self.LEN), (4097, self.LEN)):
            with self.subTest(cap=cap):
                self.setUp()
                self.k.pwrite_cap = cap
                self.assertTrue(self.run_write(length))
                writes = self.writes()
                self.assertEqual(len(writes), math.ceil(length / cap))
                done = 0
                for _, _, n, off in writes:
                    self.assertEqual((off, n), (done, length - done))
                    done += min(cap, n)
                self.assert_written(length)
                self.assert_bounded(length)

    def test_mixed_eintr_and_short_writes(self):
        self.k.pwrite_script = [('cap', 1), 'EINTR', ('cap', 4095), 'EINTR', 'EINTR', ('cap', 7)]
        self.assertTrue(self.run_write())
        self.assertEqual([c[3] for c in self.writes()], [0, 1, 1, 4096, 4096, 4096, 4103])
        self.assert_written()
        self.assert_bounded()

    def test_no_progress_is_eio(self):
        for script in (['zero'], [('cap', 100), 'zero']):
            with self.subTest(script=script):
                self.setUp()
                self.k.pwrite_script = list(script)
                self.assertFalse(self.run_write())
                self.assertEqual(self.w.env.errno, EIO)
                self.assertEqual(len(self.writes()), len(script))

    def test_over_reported_write_is_eio_without_over_read(self):
        for script in ([('over', 1)], [('cap', 10), ('over', 5)]):
            with self.subTest(script=script):
                self.setUp()
                self.k.pwrite_script = list(script)
                self.assertFalse(self.run_write())
                self.assertEqual(self.w.env.errno, EIO)
                self.assertEqual(len(self.writes()), len(script))
                self.assert_bounded()

    def test_full_tmpfs_is_enospc(self):
        self.k.fill(0)
        self.assertFalse(self.run_write())
        self.assertEqual(self.w.env.errno, ENOSPC)
        self.assertEqual(len(self.writes()), 1)
        self.assertEqual(self.k.keymap_pages(), 0)

    def test_partial_write_then_enospc(self):
        self.k.fill(1)
        self.assertFalse(self.run_write())
        self.assertEqual(self.w.env.errno, ENOSPC)
        self.assertEqual([(c[2], c[3]) for c in self.writes()], [(self.LEN, 0), (self.LEN - PAGE, PAGE)])
        self.assert_bounded()
        self.fd.reset()
        self.assertEqual(self.k.keymap_pages(), 0)

    def test_other_errors_are_returned(self):
        self.k.pwrite_script = [('errno', ENOMEM)]
        self.assertFalse(self.run_write())
        self.assertEqual(self.w.env.errno, ENOMEM)
        self.assertEqual(len(self.writes()), 1)

    def test_bad_or_read_only_fd_is_ebadf(self):
        self.assertFalse(self.run_write(fd=FD(self.k)))
        self.assertEqual(self.w.env.errno, EBADF)
        rw, ro = FD(self.k), FD(self.k)
        self.k.allocateSHMFilePair(self.LEN, rw, ro)
        self.assertFalse(self.run_write(fd=ro))
        self.assertEqual(self.w.env.errno, EBADF)

    def test_errno_is_left_alone_on_success(self):
        self.k.pwrite_script = [('cap', 5)]
        self.assertTrue(self.run_write(start_errno=ENOTTY))
        self.assertEqual(self.w.env.errno, ENOTTY)


# ------------------------------------------------------------------------------------------ patches and sources
class PatchAndSourceTest(unittest.TestCase):
    def test_lab_base_is_hyprland_v0_56_2(self):
        for path in FILES:
            self.assertEqual(hashlib.sha256(BASELINE[path].encode()).hexdigest()[:12], make_patches.BASE[path], path)

    def test_committed_patches_match_the_generator(self):
        self.assertEqual([p.name for p in PATCHES], [s[0] for s in make_patches.SERIES])
        for name, header, files in make_patches.SERIES:
            self.assertEqual(make_patches.render(name, header, files), (HERE / 'patches' / name).read_text(), name)

    def test_patches_apply_strictly_reverse_cleanly_and_touch_only_their_files(self):
        state = dict(BASELINE)
        touched = []
        for p in PATCHES:
            text = p.read_text()
            new = udiff.apply(text, state)
            self.assertEqual(udiff.apply(text, {**state, **new}, reverse=True), {k: state[k] for k in new})
            with self.assertRaises(udiff.PatchError):  # applying twice must fail, there is no fuzz
                udiff.apply(text, {**state, **new})
            touched.append(sorted(new))
            state.update(new)
        self.assertEqual(touched, [sorted([HPP, MISC, IME]), sorted([KBD, SEAT])])
        self.assertEqual(state, PATCHED)

    def test_patch_headers_are_experimental_and_carry_no_personal_data(self):
        for p in PATCHES:
            text = p.read_text()
            self.assertRegex(text.splitlines()[0], r'^Subject: \[PATCH [12]/2 EXPERIMENTAL\] ')
            self.assertNotRegex(text, r'[\w.+-]+@[\w-]+\.[\w.]+')
            self.assertNotRegex(text, r'(?m)^(From|Signed-off-by|Date):')
            self.assertNotIn('/home/', text)

    def test_patched_keyboard_paths_have_no_stores_through_shared_mappings(self):
        for path, sig in ((IME, 'void CInputMethodKeyboardGrabV2::sendKeyboardData('), (KBD, 'void IKeyboard::updateKeymapFD(')):
            self.assertIn('memcpy(', body(BASELINE[path], sig))
            patched = body(PATCHED[path], sig)
            for word in ('mmap(', 'memcpy(', 'munmap(', 'MAP_SHARED'):
                self.assertNotIn(word, patched, sig)
            self.assertEqual(patched.count('writeSHMFile('), 1 if path == IME else 2)

    def test_shm_helpers_are_unchanged_and_sparse(self):
        for sig in ('CFileDescriptor allocateSHMFile(', 'bool allocateSHMFilePair('):
            self.assertEqual(body(BASELINE[MISC], sig), body(PATCHED[MISC], sig))
            b = body(BASELINE[MISC], sig)
            self.assertIn('ftruncate(', b)
            for word in ('fallocate', 'write(', 'mmap('):
                self.assertNotIn(word, b)

    def test_helper_declared_defined_and_positional(self):
        self.assertEqual(PATCHED[HPP].count('bool                                    writeSHMFile(int fd, const char* data, size_t len);'), 1)
        self.assertEqual(PATCHED[MISC].count('bool writeSHMFile('), 1)
        self.assertIn('#include <unistd.h>\n', PATCHED[MISC])
        b = body(PATCHED[MISC], 'bool writeSHMFile(')
        self.assertEqual(re.findall(r'\b(\w*write\w*|lseek\w*)\s*\(', b), ['pwrite'])

    def test_files_that_now_read_errno_include_cerrno(self):
        for path in (IME, KBD):
            self.assertNotIn('#include <cerrno>', BASELINE[path])
            self.assertEqual(PATCHED[path].count('#include <cerrno>\n#include <cstring>\n'), 1, path)

    def test_errno_is_saved_before_logging(self):
        for path, sig in ((IME, 'void CInputMethodKeyboardGrabV2::sendKeyboardData('), (KBD, 'void IKeyboard::updateKeymapFD(')):
            b = body(PATCHED[path], sig)
            self.assertNotIn('strerror(errno)', b)
            self.assertLess(b.index('err = errno;'), b.index('strerror(err)'))

    def test_grab_remembers_the_keyboard_only_after_a_successful_write(self):
        b = body(PATCHED[IME], 'void CInputMethodKeyboardGrabV2::sendKeyboardData(')
        self.assertEqual(b.count('m_lastKeyboard = keyboard;'), 1)
        self.assertLess(b.index('writeSHMFile('), b.index('m_lastKeyboard = keyboard;'))
        self.assertLess(b.index('m_lastKeyboard = keyboard;'), b.index('sendKeymap('))

    def test_seat_checks_the_fd_before_recording_the_keymap(self):
        b = body(PATCHED[SEAT], 'void CWLKeyboardResource::sendKeymap(')
        self.assertLess(b.index('fd.isValid()'), b.index('m_lastKeymap = keymap;'))


# ------------------------------------------------------------------------------------------ do the tests catch regressions?
MUTANTS = {
    'no EINTR retry': [(MISC, '            if (errno == EINTR)\n                continue;\n', '')],
    'no zero-progress check': [(MISC, 'ret == 0 || ', '')],
    'no over-report check': [(MISC, ' || sc<size_t>(ret) > len - done', '')],
    'always write at offset 0': [(MISC, 'sc<off_t>(done)', '0')],
    'always write from the start of the data': [(MISC, 'data + done', 'data')],
    'grab: no trailing NUL written': [(IME, 'keyboard->m_xkbKeymapV1String.length() + 1)) {', 'keyboard->m_xkbKeymapV1String.length())) {')],
    'grab: keyboard remembered before the write': [
        (IME, '    if (keyboard == m_lastKeyboard)\n        return;\n',
         '    if (keyboard == m_lastKeyboard)\n        return;\n\n    m_lastKeyboard = keyboard;\n')],
    'grab: events sent after a failed write': [(IME, 'strerror(err));\n        return;\n', 'strerror(err));\n')],
    'keyboard: V1 trailing NUL not written': [
        (KBD, 'm_xkbKeymapV1String.c_str(), m_xkbKeymapV1String.length() + 1);', 'm_xkbKeymapV1String.c_str(), m_xkbKeymapV1String.length());')],
    'keyboard: second keymap not written': [(KBD, '&&\n            writeSHMFile(rwV1', '||\n            writeSHMFile(rwV1')],
    # (Dropping the explicit ro/roV1 reset() in the failure branch is an equivalent mutant: the local
    # CFileDescriptors are closed by their destructors on return a few statements later.)
    'keyboard: partly written fds kept after a failed write': [(KBD, '        if (!written) {', '        if (false) {')],
    'seat: invalid fd sent': [(SEAT, '!fd.isValid()', 'false')],
    'seat: keymap recorded before the fd check': [
        (SEAT, '    // No keymap file (creating', '    m_lastKeymap = keymap;\n\n    // No keymap file (creating')],
}


def behaviour_classes(variant):
    """Every behaviour test class, run against SOURCES[variant] instead of the patched sources."""
    out = [type(f'{c.__name__}_{variant}', (c, unittest.TestCase), {'VARIANT': variant})
           for c in (GrabContract, KeyboardContract, SeatContract, EndToEndContract)]
    out += [type(f'{c.__name__}_{variant}', (c,), {'SRC': variant}) for c in (IncidentRepro, SuccessEquivalence, WriteSHMFileTest)]
    return out


class MutationTest(unittest.TestCase):
    def test_the_unchanged_patch_passes_through_the_same_machinery(self):
        SOURCES['mutant'] = PATCHED
        try:
            result = unittest.TestResult()
            unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c)
                               for c in behaviour_classes('mutant')).run(result)
        finally:
            del SOURCES['mutant']
        self.assertTrue(result.wasSuccessful(), result.failures + result.errors)

    def test_every_mutant_is_caught(self):
        for name, edits in MUTANTS.items():
            with self.subTest(mutant=name):
                src = dict(PATCHED)
                for path, old, new in edits:
                    self.assertEqual(src[path].count(old), 1, (name, old))
                    src[path] = src[path].replace(old, new)
                SOURCES['mutant'] = src
                try:
                    result = unittest.TestResult()
                    unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c)
                                       for c in behaviour_classes('mutant')).run(result)
                finally:
                    del SOURCES['mutant']
                caught = len(result.failures) + len(result.errors)
                self.assertGreater(caught, 0, f'mutant survived: {name}')

# ------------------------------------------------------------------------------------------ the interpreter itself
class InterpreterTest(unittest.TestCase):
    TEMPLATE = 'int f(int a) {\n%s\n}\n'

    def run_src(self, text, *args, **globals_):
        env = cxxsub.Env(globals_, step_budget=10_000)
        return cxxsub.Function(env, self.TEMPLATE % text, 'int f(')(*args)

    def test_basic_semantics(self):
        self.assertEqual(self.run_src('size_t x = 0; while (x < a) { x += 3; if (x == 6) continue; } return x;', 10), 12)
        self.assertEqual(self.run_src('return a > 1 && a < 5 ? 1 : 0;', 3), 1)
        self.assertEqual(self.run_src('int x = 1; do { x = x + x; } while (x < a); return x;', 9), 16)
        self.assertEqual(self.run_src('return sc<size_t>(a) - 0x10;', 17), 1)

    def test_unknown_constructs_and_names_are_errors(self):
        for text in ('for (;;) {}', 'return (int)a;', 'return a[0];', 'switch (a) {}', 'std::vector<int> v;'):
            with self.subTest(text=text), self.assertRaises(cxxsub.CxxError):
                self.run_src(text, 1)
        with self.assertRaises(cxxsub.CxxError):
            self.run_src('return nosuchname;', 1)

    def test_step_budget_stops_unbounded_loops(self):
        with self.assertRaises(cxxsub.CxxError):
            self.run_src('while (true) {}', 1)

    def test_scope_destructors_run_on_return(self):
        closed = []

        class Owned:
            def destroy(self):
                closed.append(self)

        obj = Owned()
        self.assertEqual(self.run_src('auto x = make(); if (a) return 1; return 2;', 1, make=lambda: obj), 1)
        self.assertEqual(closed, [obj])


if __name__ == '__main__':
    program = unittest.main(verbosity=2, exit=False)
    result = program.result
    for line in WRONG_FAILURES:
        print('baseline failed for an unexpected reason:', line, file=sys.stderr)
    print(f'summary: {result.testsRun} run, {len(result.expectedFailures)} expected baseline failures, '
          f'{len(result.unexpectedSuccesses)} unexpected successes, {len(result.failures)} failures, '
          f'{len(result.errors)} errors, {len(result.skipped)} skipped', file=sys.stderr)
    sys.exit(0 if result.wasSuccessful() and not WRONG_FAILURES else 1)
