#!/usr/bin/python3 -IB
"""Does --reuse need its second hash? Real Shots code, fake files in memory, no child process.

test_reuse.py          run the tests
test_reuse.py table    print the read counts and the outcome of every change as JSON"""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as h


def guard(event, args):
    """Fail if anything tries to start a program or write a real file."""
    if event in ('subprocess.Popen', 'os.system', 'os.exec', 'os.fork', 'os.forkpty', 'os.posix_spawn'):
        raise RuntimeError('a test tried to start a program')
    if event == 'open' and isinstance(args[2], int) and args[2] & 0o3 and args[0] != '/dev/null':
        raise RuntimeError(f'a test tried to write {args[0]}')


sys.addaudithook(guard)
VERSIONS = h.versions()
EDIT = 'edit/0001-a.mov'
OLD, STAGED, NEW = '/out/one/' + EDIT, '/out/.staging/' + EDIT, '/out/two/' + EDIT
FLIP = h.BLOCK + 100  # Picture data, so FFprobe has nothing to complain about.


# Ways to change a file. All keep its size and modification time.
def write(disk, path):
    """An ordinary write followed by a restored modification time. Linux still moves ctime."""
    node = disk.nodes[path]
    node.data[FLIP] ^= 1
    disk.tick(node, data=False)


def mapped(disk, path):
    """A second write through a mapping that is already dirty. Linux moves no timestamp at all."""
    disk.nodes[path].data[FLIP] ^= 1


def swap(disk, path):
    """Another file renamed over this one."""
    old = disk.nodes[path]
    data = bytearray(old.data)
    data[FLIP] ^= 1
    disk.add(path, data).mtime = old.mtime


def link(disk, path):
    """A link to a changed movie, in place of the file."""
    swap(disk, path)
    disk.nodes['/out/elsewhere.mov'] = disk.nodes[path]
    disk.add(path, kind=0o120000, target='/out/elsewhere.mov')


def touch(disk, path):
    """Permissions or attributes only. The contents are the same."""
    disk.tick(disk.nodes[path], data=False)


def renumber(disk, path):
    """exFAT makes up inode numbers and rounds times when a file is loaded again."""
    node = disk.nodes[path]
    node.ino, node.ctime = next(disk.inos), node.ctime//10**7*10**7


def around(module, name, before=None, after=None):
    """Call before(first argument) and after(first argument), once each, around a real function."""
    real, todo = getattr(module, name), dict(before=before, after=after)

    def call(first, *rest, **options):
        if act := todo.pop('before', None):
            act(first)
        result = real(first, *rest, **options)
        if act := todo.pop('after', None):
            act(first)
        return result
    setattr(module, name, call)


def when_read(disk, wanted, offset, act):
    """Act once, when the tool itself reads this far into a file."""
    def look(path, at):
        if disk.reader == 'shots' and path == wanted and at >= offset:
            disk.on_read = None
            act()
    disk.on_read = look


# Each step of a reuse, in order, and the file that is changed there.
STEPS = {
    'old movie, before the copy': (OLD, lambda lab, act: around(lab.m.ledger, 'checked_copy', before=lambda _: act())),
    'copy, before the first hash': (STAGED, lambda lab, act: around(lab.m.ledger.fcntl, 'ioctl', after=lambda _: act())),
    'copy, during the first hash': (STAGED, lambda lab, act: when_read(lab.disk, STAGED, 8*h.BLOCK, act)),
    'copy, between hash and FFprobe': (STAGED, lambda lab, act: around(lab.m.studio, 'verify_result', before=lambda _: act())),
    'copy, during FFprobe': (STAGED, lambda lab, act: setattr(lab.probe, 'midway', lambda _: act())),
    'copy, after FFprobe': (STAGED, lambda lab, act: around(lab.m.studio, 'verify_result', after=lambda _: act())),
    'copy, after the receipt entry': (STAGED, lambda lab, act: around(lab.m.encode, 'validate', after=lambda _: act())),
}
CHANGES = [write, mapped, swap, link, touch, renumber]


RESULTS = {}


def outcome(version, step, change):
    """What the user ends up with after one change at one step of reusing a single movie. Runs are repeatable,
    so an unchanged version is run once, even when the mutants below run the same tests again."""
    key = (tuple(VERSIONS[version].values()), step, change)
    if key not in RESULTS:
        state, reason, lab = attempt(version, step, change)
        copy = lab.disk.nodes.get(NEW)
        RESULTS[key] = state, reason, dict(ffprobe=lab.disk.total('bytes', 'ffprobe'), size=copy and len(copy.data),
                                           read=lab.disk.reads['shots', STAGED, 'bytes'])
    return RESULTS[key]


def attempt(version, step, change):
    lab = h.Lab(VERSIONS[version])
    lab.make('/out/one', names='a', modes=['edit'])
    good = bytes(lab.disk.nodes[OLD].data)
    path, plant = STEPS[step]
    done = []

    def act():
        if not done:
            done.append(change(lab.disk, path))
    lab.disk.reads.clear()
    plant(lab, act)
    try:
        result = lab.make('/out/two', '/out/one', names='a', modes=['edit'])
    except lab.m.runtime.Error as error:
        assert done and '/out/two' not in lab.disk.nodes
        return 'stopped', str(error), lab
    assert result['shots'][0]['reused'] and lab.encoded == ['0001-a']
    if not done:
        return 'not reached', '', lab  # This version never reads the copy at that step.
    same = bytes(lab.disk.find(NEW).data) == good
    try:
        lab.verify('/out/two')
    except lab.m.runtime.Error as error:
        return 'caught later', str(error), lab
    return ('saved' if same else 'accepted changed'), '', lab


def table():
    return {f'{step}: {change.__name__}': {version: outcome(version, step, change)[0] for version in VERSIONS}
            for step in STEPS for change in CHANGES}


def reads(versions=None):
    rows = {}
    for version in versions or VERSIONS:
        for cow in (True, False):
            lab = h.Lab(VERSIONS[version], cow)
            lab.make('/out/one')
            lab.disk.reads.clear()
            made = lab.make('/out/two', '/out/one')
            rows[f"{version}, {'clone' if cow else 'copy'}"] = dict(
                movie_bytes=sum(o['bytes'] for s in made['shots'] for o in s['outputs'].values()),
                read_bytes=lab.disk.total('bytes'), read_calls=lab.disk.total('calls'),
                ffprobe_model_bytes=lab.disk.total('bytes', 'ffprobe'))
    return rows


class Reads(unittest.TestCase):
    def test_one_pass_is_enough(self):
        rows = reads()
        size = rows['current, clone']['movie_bytes']
        sound = 2*4096  # Two movies copy the sound, and the packet check hashes those bytes too.
        passes = {'current': (2, 3), 'combined': (2, 3), 'candidate': (1, 2), 'compare both': (2, 3),
                  'hash last': (1, 2), 'hash while copying': (1, 1), 'trust timestamps': (0, 1)}
        for version, counts in passes.items():
            for how, count in zip(('clone', 'copy'), counts):
                row = rows[f'{version}, {how}']
                self.assertEqual((row['movie_bytes'], row['read_bytes']), (size, count*size + sound), (version, how))
                self.assertEqual(row['ffprobe_model_bytes'], rows['current, clone']['ffprobe_model_bytes'])
        # Six movies just over 1 MiB, 256 KiB per read, one short read and one at the end of the file.
        self.assertEqual(rows['combined, clone']['read_calls'] - rows['candidate, clone']['read_calls'], 6*6)

    def test_batches_are_identical(self):
        for cow in (True, False):
            made = {}
            for version in ('current', 'combined', 'candidate'):
                lab = h.Lab(VERSIONS[version], cow)
                lab.make('/out/one')
                lab.make('/out/two', '/out/one')
                lab.make('/out/three', '/out/two')  # Reusing a reused batch.
                made[version] = {name: bytes(node.data) for name, node in lab.disk.nodes.items() if name.startswith('/out/')}
                self.assertEqual(lab.encoded, ['0001-a', '0002-b'])
                for name in ('one', 'two', 'three'):
                    lab.verify('/out/' + name)
            self.assertEqual(made['candidate'], made['combined'])
            self.assertEqual(made['candidate'], made['current'])
            receipt = made['candidate']['/out/two/shots.json']
            self.assertNotIn(b'identity', receipt)
            shots = json.loads(receipt)['shots']
            self.assertEqual({m for s in shots for m in s['processing']['recovered'].values()}, {'clone' if cow else 'copy'})

    def test_readers_do_not_matter(self):
        lab = h.Lab(VERSIONS['candidate'])
        lab.make('/out/one', names='a', modes=['edit'])
        lab.disk.reads.clear()
        with lab.P(OLD).open('rb') as player:
            player.read(1000)
            around(lab.m.studio, 'verify_result', before=lambda path: path.read_bytes(), after=lambda path: path.read_bytes())
            lab.make('/out/two', '/out/one', names='a', modes=['edit'])
            player.read()
        lab.verify('/out/two')


class Changes(unittest.TestCase):
    def test_nothing_changed_is_accepted(self):
        for step in STEPS:
            for change in (write, mapped, swap, link):
                with self.subTest(step=step, change=change.__name__):
                    before, _, _ = outcome('combined', step, change)  # The hash steps exist in both versions.
                    after, reason, _ = outcome('candidate', step, change)
                    self.assertIn(after, ('stopped', 'caught later'))
                    if before == 'stopped':
                        self.assertEqual(after, 'stopped')
                    if after == 'caught later' and change is not link:
                        self.assertIn('Modified delivery', reason)

    def test_ordinary_changes_stop_the_export(self):
        for step in STEPS:
            if step != 'copy, after the receipt entry':
                for change in (write, swap, link):
                    self.assertEqual(outcome('candidate', step, change)[0], 'stopped', (step, change.__name__))

    def test_the_second_hash_accepts_changes_today(self):
        for version in ('current', 'combined'):
            for step in ('copy, during the first hash', 'copy, between hash and FFprobe', 'copy, after FFprobe'):
                for change in (write, mapped, swap):
                    self.assertEqual(outcome(version, step, change)[0], 'accepted changed', (version, step, change))
                    self.assertNotEqual(outcome('candidate', step, change)[0], 'accepted changed')

    def test_same_message_for_a_damaged_old_movie(self):
        for version in ('current', 'combined', 'candidate'):
            for change in (write, mapped, swap):
                state, reason, facts = outcome(version, 'old movie, before the copy', change)
                self.assertEqual((state, reason), ('stopped', 'A prior delivery failed SHA-256 verification.'))
                self.assertEqual(facts['ffprobe'], 0)  # FFprobe never sees the damaged file.

    def test_same_contents_are_never_refused(self):
        # A changed identity is only a reason to read again, never a reason to fail.
        for step in STEPS:
            for change in (touch, renumber):
                if step == 'copy, during FFprobe':
                    continue  # Every version, including today's, stops when the file is touched while FFprobe runs.
                with self.subTest(step=step, change=change.__name__):
                    state, _, facts = outcome('candidate', step, change)
                    self.assertEqual((state, outcome('combined', step, change)[0]), ('saved', 'saved'))
                    again = step in ('copy, during the first hash', 'copy, between hash and FFprobe', 'copy, after FFprobe')
                    self.assertEqual(facts['read'], facts['size'] * (2 if again else 1))

    def test_copy_while_the_old_movie_is_being_written(self):
        # Without copy-on-write, the copy can mix two states of the file.
        for change in (write, mapped):
            for version in ('current', 'combined', 'candidate'):
                lab = h.Lab(VERSIONS[version], cow=False)
                lab.make('/out/one', names='a', modes=['edit'])
                when_read(lab.disk, OLD, 0, lambda: change(lab.disk, OLD))
                with self.assertRaisesRegex(lab.m.runtime.Error, 'changed during the job|SHA-256'):
                    lab.make('/out/two', '/out/one', names='a', modes=['edit'])

    def test_a_receipt_edited_to_match_another_movie(self):
        # The hash agrees, so only FFprobe's packet check can refuse. That pass has to stay.
        def shorter(data):
            head, _, rest = data.partition(b'\n')
            head = json.loads(head)
            head['frames'] -= 1
            return ((json.dumps(head) + '\n').encode() + rest)[:len(data) - h.BLOCK]

        def other_sound(data):
            return data[:-1] + bytes([data[-1] ^ 1])
        for name, edit, wanted in (('a', shorter, 'frame count'), ('b', other_sound, 'copied audio')):
            for version in ('combined', 'candidate'):
                lab = h.Lab(VERSIONS[version])
                lab.make('/out/one', names=name, modes=['edit'])
                node = lab.disk.nodes[f'/out/one/edit/0001-{name}.mov']
                receipt = lab.disk.nodes['/out/one/shots.json']
                data = json.loads(receipt.data)
                node.data[:] = edit(bytes(node.data))
                row = data['shots'][0]['outputs']['edit']
                row['bytes'], row['sha256'] = len(node.data), h.hashlib.sha256(node.data).hexdigest()
                receipt.data[:] = json.dumps(data).encode()
                with self.assertRaisesRegex(lab.m.runtime.Error, wanted):
                    lab.make('/out/two', '/out/one', names=name, modes=['edit'])

    def test_a_receipt_that_does_not_match(self):
        for key, value, wanted in (('sha256', '0'*64, 'SHA-256'), ('bytes', 5, 'changed size'), ('file', 'x', 'media path')):
            lab = h.Lab(VERSIONS['candidate'])
            lab.make('/out/one', names='a', modes=['edit'])
            receipt = lab.disk.nodes['/out/one/shots.json']
            data = json.loads(receipt.data)
            data['shots'][0]['outputs']['edit'][key] = value
            receipt.data[:] = json.dumps(data).encode()
            with self.assertRaisesRegex(lab.m.runtime.Error, wanted):
                lab.make('/out/two', '/out/one', names='a', modes=['edit'])


class Invalidation(unittest.TestCase):
    """What decides between reusing a shot and encoding it again. The patch does not change this."""
    def reused(self, prepare, **options):
        got = []
        for version in ('combined', 'candidate'):
            lab = h.Lab(VERSIONS[version])
            lab.make('/out/one')
            prepare(lab.disk)
            made = lab.make('/out/two', '/out/one', **options)
            for shot in made['shots']:  # Each receipt entry describes the file that was really saved.
                for row in shot['outputs'].values():
                    data = lab.disk.nodes['/out/two/' + row['file']].data
                    self.assertEqual(row['sha256'], h.hashlib.sha256(data).hexdigest())
            lab.verify('/out/two')
            got.append([shot['reused'] for shot in made['shots']])
        self.assertEqual(*got)
        return got[0]

    def test_source_frames(self):
        frame = '/renders/a.0003.png'

        def rewrite(disk):  # New contents, same size and modification time.
            disk.nodes[frame].data[0] ^= 1
            disk.tick(disk.nodes[frame], data=False)
        self.assertEqual(self.reused(lambda disk: None), [True, True])
        for change in (rewrite, lambda disk: touch(disk, frame), lambda disk: renumber(disk, frame)):
            self.assertEqual(self.reused(change), [False, True])
        self.assertEqual(self.reused(lambda disk: touch(disk, '/renders/b.0003.png')), [True, False])
        self.assertEqual(self.reused(lambda disk: touch(disk, '/renders/b.wav')), [True, False])

    def test_settings(self):
        self.assertEqual(self.reused(lambda disk: None, tool='new build'), [False, False])
        self.assertEqual(self.reused(lambda disk: None, code='02:00:00:00'), [False, False])
        self.assertEqual(self.reused(lambda disk: None, names='ba'), [False, False])  # Timecode moves with order.
        self.assertEqual(self.reused(lambda disk: None, names='b', code='01:00:00:16'), [True])

    def test_old_movie_metadata_does_not_matter(self):
        self.assertEqual(self.reused(lambda disk: touch(disk, OLD)), [True, True])


class Alternatives(unittest.TestCase):
    """Why the other ways to save a read were not chosen."""
    def test_hash_last_shows_ffprobe_a_damaged_movie(self):
        for version, wanted in (('candidate', 'SHA-256'), ('hash last', None)):
            lab = h.Lab(VERSIONS[version])
            lab.make('/out/one', names='a', modes=['edit'])
            lab.disk.nodes[OLD].data[0] ^= 1  # The part FFprobe parses.
            lab.disk.reads.clear()
            with self.assertRaises(ValueError) as caught:
                lab.make('/out/two', '/out/one', names='a', modes=['edit'])
            self.assertEqual('SHA-256' in str(caught.exception), bool(wanted))
            self.assertEqual(lab.disk.total('bytes', 'ffprobe') > 0, not wanted)

    def test_hash_while_copying_misses_a_bad_write(self):
        for version in ('combined', 'candidate', 'hash while copying'):
            lab = h.Lab(VERSIONS[version], cow=False)
            lab.make('/out/one', names='a', modes=['edit'])
            around(lab.m.ledger, 'checked_copy', before=lambda _: setattr(lab.disk, 'garble', True))
            around(lab.m.studio, 'verify_result', before=lambda _: setattr(lab.disk, 'garble', False))
            if version != 'hash while copying':
                with self.assertRaisesRegex(lab.m.runtime.Error, 'SHA-256'):
                    lab.make('/out/two', '/out/one', names='a', modes=['edit'])
                continue
            lab.make('/out/two', '/out/one', names='a', modes=['edit'])
            with self.assertRaisesRegex(lab.m.runtime.Error, 'Modified delivery'):
                lab.verify('/out/two')

    def test_trusting_timestamps_misses_a_changed_old_movie(self):
        step = 'old movie, before the copy'
        self.assertEqual(outcome('candidate', step, mapped)[0], 'stopped')
        self.assertEqual(outcome('trust timestamps', step, mapped)[0], 'caught later')


class Patch(unittest.TestCase):
    def test_applies_and_reverses_exactly(self):
        combined, new, patch = VERSIONS['combined'], VERSIONS['candidate'], h.PATCH.read_text()
        self.assertEqual(sorted(rel for rel in new if new[rel] != combined[rel]), ['shots/encode.py', 'shots/ledger.py'])
        self.assertEqual(h.apply(new, patch, reverse=True), combined)
        now, _ = h.sources()
        self.assertEqual(h.apply(combined, h.COMBINED.read_text(), reverse=True), now)

    def test_interfaces_used_by_the_reviewed_tests(self):
        # resilience/movie-read/test_combined.py replaces checked_copy with a function that returns only a method.
        lab = h.Lab(VERSIONS['candidate'])
        made = lab.make('/out/one', names='a')
        reuse, seen = lab.m.ledger.Reuse(lab.P('/out/one')), []
        lab.m.ledger.checked_copy = lambda source, dest, info: seen.append(set(info)) or 'copy'
        self.assertEqual(reuse(made['shots'][0], lab.P('/new')), dict(frames=16, recovered=dict.fromkeys(lab.MODES, 'copy')))
        self.assertEqual(seen, [{'file', 'bytes', 'sha256'}]*3)
        self.assertIsNone(reuse(dict(fingerprint='e'*64), lab.P('/new')))

    def test_every_new_line_is_needed(self):
        ledger, encode = 'shots/ledger.py', 'shots/encode.py'
        compare = "if prior and rt.signature(path.lstat())==prior['identity']:"
        mutants = {
            'no first hash': (ledger, h.HASH_ONE, ''),
            'no identity check': (encode, compare, 'if prior:'),
            'identity taken after hashing': (ledger, h.HASH_ONE, h.HASH_ONE + "    info['identity']=signature(dest.lstat())\n"),
            'no comparison after reading again': (encode, "need(not prior or info['sha256']==prior['sha256'],", 'need(True,'),
            'previous shot not forgotten': (ledger, '        self.checked={}\n', "        self.checked=getattr(self,'checked',{})\n"),
        }
        load = unittest.defaultTestLoader
        suite = [test for case in (Reads, Changes, Invalidation) for test in load.loadTestsFromTestCase(case)]
        good = VERSIONS['candidate']
        self.addCleanup(VERSIONS.__setitem__, 'candidate', good)
        for name, (rel, old, new) in mutants.items():
            VERSIONS['candidate'] = h.once(good, rel, (old, new))
            result = unittest.TestResult()
            unittest.TestSuite(suite).run(result)
            self.assertFalse(result.wasSuccessful(), name)
            # A mutant that is simply broken code would prove nothing.
            self.assertFalse([text for _, text in result.errors if 'runtime.Error' not in text], name)


if __name__ == '__main__':
    if sys.argv[1:] == ['table']:
        print(json.dumps(dict(reads=reads(), changes=table()), indent=1))
    else:
        unittest.main()
