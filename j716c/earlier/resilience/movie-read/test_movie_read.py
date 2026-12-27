"""Shots sidecar checks and movie inspection bounds on tiny fakes. No media, players or child processes."""
from contextlib import contextmanager
from functools import cache
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fixtures as f

TEXTS = f.texts(True)
STOCK = f.modules(f.texts(False))
OLD = f.modules(TEXTS)
NEW = f.modules(f.proposal(TEXTS))
SHOTS = 9999
MIB = 1 << 20


@contextmanager
def folder():
    with tempfile.TemporaryDirectory(dir=HERE, prefix='.work-') as name:
        yield Path(name)


def export(mods, base, data):
    mods['timeline'].write(data, base)
    mods['ledger'].receipt(base, data)


def outcome(mods, base):
    try:
        mods['ledger'].verify(base)
    except Exception as error:
        return type(error).__name__, str(error).replace(str(base), '')
    return 'accepted'


CASES = {
    'one shot': dict(shots=1),
    'mixed sound': dict(shots=3, wav=lambda i: i == 2),
    'no sound': dict(shots=2, wav=lambda i: False),
    'edit only': dict(shots=2, variants=('edit',)),
    'review only': dict(shots=2, variants=('review',)),
    'review first': dict(shots=2, variants=('review', 'proxy')),
    'composed and decomposed': dict(shots=2, title='', mark=lambda i: ('Caf\u00e9', 'Cafe\u0301')[i-1]),
    'emoji, quotes, controls': dict(shots=2, title='\U0001f3ac "a\\b"\x01\x7f\u2028 '),
    'undecodable name': dict(shots=2, title='take\udcff\udc80'),
    'title like the outline': dict(shots=2, title='clips'),
    'more shots': dict(shots=45),
}


def reformat(**options):
    return lambda raw: json.dumps(json.loads(raw), **options).encode()


def edit(change):
    def apply(raw):
        data = json.loads(raw)
        change(data['tracks']['children'])
        return (json.dumps(data, indent=2)+'\n').encode()
    return apply


def integers(raw):
    return raw.replace(b'.0,', b',')


# name: (change to edit.otio, expected to be accepted)
CHANGES = {
    'compact': (reformat(separators=(',', ':')), True),
    'sorted keys': (reformat(indent=2, sort_keys=True), True),
    'plain integers': (integers, True),
    'no final newline': (lambda raw: raw[:-1], True),
    'extra blank lines': (lambda raw: raw+b'\n\n', True),
    'text after the end': (lambda raw: raw+b'{}', False),
    'cut in half': (lambda raw: raw[:len(raw)//2], False),
    'end missing': (lambda raw: raw[:-3], False),
    'same length edit, outline': (lambda raw: raw.replace(b'Timeline.1', b'Timeline.2', 1), False),
    'same length edit, second outline': (lambda raw: raw.replace(b'"Sound"', b'"Audio"', 1), False),
    'same length edit, last clip': (lambda raw: b'0014-scene'.join(raw.rsplit(b'0014-Scene', 1)), False),
    'moved clip': (edit(lambda t: t[0]['children'].reverse()), False),
    'dropped clip': (edit(lambda t: t[0]['children'].pop()), False),
    'dropped sound': (edit(lambda t: t.pop()), False),
    'other target': (edit(lambda t: t[0]['children'][0]['media_references']['DEFAULT_MEDIA'].update(
        target_url='../elsewhere.mov')), False),
    'byte order mark': (lambda raw: b'\xef\xbb\xbf'+raw, True),
    'not text': (lambda raw: b'\xff'*40, False),
}


def altered(base, change):
    """Change one timeline and record its new hash, so only the timeline check can notice."""
    path = base/'edit.otio'
    raw = change(path.read_bytes())
    path.write_bytes(raw)
    receipt = base/'shots.json'
    data = json.loads(receipt.read_bytes())
    data['artifacts']['edit.otio'] = hashlib.sha256(raw).hexdigest()
    receipt.write_text(json.dumps(data))


@cache
def decisions(name):
    """Outcome of every change under one set of modules, starting from the same export each time."""
    mods = {'old': OLD, 'new': NEW}.get(name) or f.modules(f.proposal(TEXTS, BROKEN))
    found = {}
    with folder() as base:
        export(OLD, base, f.batch(OLD, base, 14))
        clean = {base/item: (base/item).read_bytes() for item in ('edit.otio', 'shots.json')}
        for label, (change, _) in CHANGES.items():
            for path, raw in clean.items():
                path.write_bytes(raw)
            altered(base, change)
            found[label] = outcome(mods, base)
    return found


def BROKEN(text):
    """A comparison that forgets to look past the last expected byte."""
    return f.candidate.once(text, 'return not os.pread(src.fd,1,offset)', 'return True')


class Sidecars(unittest.TestCase):
    def test_same_files_and_both_directions(self):
        for name, options in CASES.items():
            with self.subTest(name), folder() as a, folder() as b:
                first, second = f.batch(STOCK, a, **options), f.batch(NEW, b, **options)
                export(STOCK, a, first)
                export(NEW, b, second)
                names = sorted(p.name for p in a.iterdir() if p.is_file())
                self.assertEqual(names, sorted(p.name for p in b.iterdir() if p.is_file()))
                for item in names:
                    self.assertEqual((a/item).read_bytes(), (b/item).read_bytes(), item)
                self.assertEqual(NEW['ledger'].verify(a), json.loads((a/'shots.json').read_bytes()))
                self.assertEqual(outcome(OLD, b), 'accepted')

    def test_same_decisions(self):
        new = decisions('new')
        for name, (_, accepted) in CHANGES.items():
            with self.subTest(name):
                self.assertEqual(new[name] == 'accepted', accepted, new[name])
                self.assertNotIn('Modified', str(new[name]))  # Refused by the timeline check, not by a hash.
        self.assertEqual(new, decisions('old'))

    def test_order(self):
        # The diff needs read_sidecar() from the combined proposal and must refuse the current sources.
        with self.assertRaisesRegex(ValueError, 'patch context'):
            f.proposal(f.texts(False))
        after = f.proposal(TEXTS)
        self.assertEqual({k for k in TEXTS if TEXTS[k] != after[k]}, {'shots/ledger.py', 'shots/timeline.py'})

    def test_references_on_disk(self):
        def symlink(path):
            path.rename(path.with_suffix('.real'))
            path.symlink_to(path.with_suffix('.real').name)
        for name, change in (('missing', Path.unlink), ('link', symlink)):
            with self.subTest(name), folder() as base:
                data = f.batch(OLD, base, 2)
                export(OLD, base, data)
                change(base/data['shots'][1]['outputs']['edit']['file'])
                for mods in (OLD, NEW):
                    with mods['runtime'].Source(base/'edit.otio') as src, \
                         self.assertRaisesRegex(ValueError, 'Broken OTIO reference'):
                        if mods is NEW:
                            mods['timeline'].check_file(src, data, 'edit', base)
                        else:
                            mods['timeline'].validate(json.loads((base/'edit.otio').read_bytes()), data, 'edit', base)

    def test_own_files_are_never_parsed(self):
        def parse(*_):
            raise AssertionError('parsed a whole timeline')
        fake = SimpleNamespace(loads=parse, JSONEncoder=json.JSONEncoder)
        with folder() as base, patch.object(NEW['timeline'], 'json', fake):
            data = f.batch(NEW, base, 14)
            export(NEW, base, data)
            NEW['ledger'].verify(base)
            altered(base, CHANGES['compact'][0])
            with self.assertRaisesRegex(AssertionError, 'parsed'):
                NEW['ledger'].verify(base)

    def test_negative_control(self):
        old, broken = decisions('old'), decisions('broken')
        self.assertEqual([name for name in old if old[name] != broken[name]], ['text after the end'])


class Memory(unittest.TestCase):
    def slopes(self, mods):
        """Bytes per added shot between 30 and 90 shots for each step, and the fixed parts."""
        def check(data, base):
            with mods['runtime'].Source(base/'edit.otio') as src:
                if mods is NEW:
                    mods['timeline'].check_file(src, data, 'edit', base)
                else:
                    mods['timeline'].validate(json.loads(mods['runtime'].read_sidecar(src, 128 << 20)),
                                              data, 'edit', base)
        rows = []
        for count in (30, 60, 90):
            with folder() as base:
                data = f.batch(mods, base, count)
                write = f.traced(lambda: mods['timeline'].write(data, base))[1]
                mods['ledger'].receipt(base, data)
                _, read, kept = f.traced(lambda: mods['ledger'].read_batch(base))
                rows.append((write, f.traced(lambda: check(data, base))[1], read, kept,
                             f.traced(lambda: mods['ledger'].Reuse(base))[2]))
        # The middle size must sit on the same line, otherwise the extrapolation means nothing.
        for low, mid, high in zip(*rows):
            self.assertLess(abs(mid-(low+high)/2), max(high*.06, 30_000))
        slope = [(c-a)/60 for a, c in zip(rows[0], rows[2])]
        return slope, [low-30*s for low, s in zip(rows[0], slope)]

    def test_bound(self):
        old, _ = self.slopes(OLD)
        new, fixed = self.slopes(NEW)
        # Verify holds the receipt while it checks a timeline. Measuring the whole command on a few shots
        # would mislead, because its fixed 256 KiB hash buffer is larger than these small timelines.
        for row in (old, new):
            row.append(max(row[2], row[3]+row[1]))
        names = ('export: write and recheck', 'verify: check a timeline', 'read the receipt', 'receipt, kept',
                 'reuse: kept index', 'verify in total (derived)')
        print()
        for name, a, b in zip(names, old, new):
            print(f'  {name:27} {a:7,.0f} -> {b:6,.0f} bytes/shot   at {SHOTS:,}: '
                  f'{a*SHOTS/MIB:5.0f} -> {b*SHOTS/MIB:4.0f} MiB')
        self.assertLess(max(fixed), 300_000)
        for step, limit in ((0, 35), (1, 35), (5, 90)):
            self.assertGreater(old[step]*SHOTS, 140*MIB)
            self.assertLess(new[step]*SHOTS, limit*MIB)
        for step in (2, 3, 4):  # Not changed by this patch.
            self.assertAlmostEqual(old[step], new[step], delta=old[step]*.05)

    def test_valid_projects_fit_the_size_limits(self):
        # Close to the longest name a file system allows, mostly characters that JSON expands sixfold.
        sizes = []
        for count in (4, 12):
            with folder() as base:
                export(NEW, base, f.batch(NEW, base, count, title='x'*70+'\x01'*175, first=9_999_000_000))
                sizes.append([(base/name).stat().st_size for name in ('edit.otio', 'shots.json', 'review.m3u')])
        worst = [(b-a)/8*SHOTS for a, b in zip(*sizes)]
        print('\n  worst names at', f'{SHOTS:,} shots:', ', '.join(f'{n} {w/MIB:.1f} MiB' for n, w in zip(
            ('timeline', 'receipt', 'playlist'), worst)))
        for size, limit in zip(worst, (128, 64, 1)):
            self.assertLess(size, limit*MIB*.9)

    def test_receipt_limit_before_reading(self):
        ledger = NEW['ledger']

        class Large:
            def __init__(self, path):
                self.before, self.fd = (0, 0, (64 << 20)+1, 0, 0), -1

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass
        with folder() as base, patch.object(ledger, 'Source', Large), \
             patch.object(ledger.os, 'pread', side_effect=AssertionError('read')), \
             self.assertRaisesRegex(ValueError, 'Unexpected receipt size'):
            ledger.read_batch(base)


class Inspection(unittest.TestCase):
    """Movie inspection already streams. These are controls for the existing bounds, not a change."""
    def audit(self, frames):
        movie = NEW['movie']

        class Report:
            def __init__(self, *_, **__):
                self.stdout = (b'stream_index=0|pts=%d|dts=%d|duration=1|pos=0|size=9|flags=K__\n' % (n, n)
                               for n in range(frames))

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def wait(self, timeout=None):
                return 0

            def poll(self):
                return 0
        video = dict(index=0, codec_name='prores', time_base='1/24')
        clip = movie.Movie((1920, 1080), movie.Fraction(24), frames, video, None, None)
        source = SimpleNamespace(url='fake', fd=-1)
        with patch.object(movie.sp, 'Popen', Report), patch.object(tempfile, 'tempdir', str(HERE)):
            return f.traced(lambda: movie.audit(source, clip))[1]

    def test_packets_cost_one_byte_per_frame(self):
        self.audit(10)
        small, large = self.audit(2000), self.audit(10000)
        print(f'\n  movie audit: {(large-small)/8000:.2f} bytes/frame, {small-2000:,} fixed')
        self.assertLess((large-small)/8000, 1.5)
        self.assertLess(small, 200_000)

    def test_frame_limit(self):
        movie = NEW['movie']
        make = lambda n: movie.Movie((1920, 1080), movie.Fraction(24), n, None, None, None)
        make(10_000_000)
        with self.assertRaisesRegex(ValueError, 'frame count'):
            make(10_000_001)


if __name__ == '__main__':
    unittest.main()
