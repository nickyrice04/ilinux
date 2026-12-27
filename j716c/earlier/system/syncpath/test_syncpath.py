"""Offline checks. Reads source and saved results. Syncs nothing and starts no app."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import evidence
import model

HERE = Path(__file__).resolve().parent
TOP = HERE.parents[2]
APP = TOP/'parity/bin/dsh-build/app'
LINUX = TOP/'summit/sleep/upstream/src58/linux-84734bd09c79f298a478c7483a1ba611621d6964'
ROOTS = {'xnu': HERE/'sources', 'linux58': LINUX, 'dsh': APP, 'bench': Path.home()/'eyelinux/benchmarks'}
PACKAGE = 'packages/session/session-checkpoint-policy/'


class Sources(unittest.TestCase):
    def test_every_cited_line(self):
        rows = [r.split('|', 3) for r in (HERE/'anchors.txt').read_text().splitlines() if r and r[0] != '#']
        self.assertGreater(len(rows), 60)
        cache = {}
        for root, name, line, text in rows:
            path = ROOTS[root]/name
            lines = cache.setdefault(path, path.read_text(errors='replace').splitlines())
            with self.subTest(file=name, line=line):
                self.assertIn(text, lines[int(line) - 1])

    def test_downloads_match_their_record(self):
        for row in (HERE/'SOURCES.sha256').read_text().splitlines():
            digest, name = row.split()
            self.assertEqual(hashlib.sha256((HERE/'sources'/name).read_bytes()).hexdigest(), digest, name)

    def test_79_log_change_is_only_a_lock_variant(self):
        new = (HERE/'sources/linux79-treelog/tree-log.c').read_bytes()
        self.assertEqual(hashlib.sha1(b'blob %d\0' % len(new) + new).hexdigest(),
                         'a1b382ae1b7542d55a082cf4c38eb8a89bc2278d')
        text = new.decode()
        for a, b in (('\t\t\tunsigned long irq_flags;\n\n', ''),
                     ('spin_lock_irqsave(&inode->ordered_tree_lock, irq_flags)', 'spin_lock(&inode->ordered_tree_lock)'),
                     ('spin_unlock_irqrestore(&inode->ordered_tree_lock, irq_flags)',
                      'spin_unlock(&inode->ordered_tree_lock)')):
            self.assertEqual(text.count(a), 1)
            text = text.replace(a, b)
        self.assertEqual(text, (LINUX/'fs/btrfs/tree-log.c').read_text())


class Evidence(unittest.TestCase):
    def test_saved_medians(self):
        saved = evidence.storage()
        self.assertEqual(saved['51'][0], [6000.6, 5998.9, 6001.7])
        self.assertEqual(saved['58'][0], [6980.0, 6979.4, 6975.9])
        self.assertEqual(saved['kernel not recorded'][0], [6011.1, 6039.7, 6093.6])


class Crash(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plain, cls.hook = model.summary(False), model.summary(True)

    def test_staged_adds_no_crash_state(self):
        for total, rows in (self.plain, self.hook):
            self.assertGreater(total, 200)
            row = rows['staged']
            self.assertEqual((row['new_states'], row['unsafe_effects'], row['more_syncs']), (0, 0, 0))
            self.assertGreater(row['fewer_syncs'], 0)

    def test_broken_policies_are_caught(self):
        for _, rows in (self.plain, self.hook):
            for name in ('no request checkpoint', 'no tool checkpoint'):
                self.assertGreater(rows[name]['new_states'], 0)
                self.assertGreater(rows[name]['unsafe_effects'], 0)
        self.assertGreater(self.hook[1]['no step checkpoint']['new_states'], 0)

    def test_wider_change_lets_a_hook_run_first(self):
        self.assertEqual(self.plain[1]['wide']['new_states'], 0)
        self.assertGreater(self.hook[1]['wide']['new_states'], 0)

    def test_timer_only_covers_a_continuation_that_never_reaches_the_model(self):
        for path, row in model.explore():
            if row['staged'].durable < row['current'].durable:
                name, answer = path[-1]
                step = int(name[-1])
                self.assertIn((name[:-1], answer), {('prepare', 'throw'), ('outer', 'reject')})
                self.assertGreater(step, 1)
                self.assertEqual(dict(path)[f'steer{step - 1}'], 0)

    def test_checkpoint_counts(self):
        for steps in range(11):
            for tools in (1, 2):
                self.assertEqual(model.tool_turn('current', steps, tools), 2 + (2 + tools) * steps)
                self.assertEqual(model.tool_turn('staged', steps, tools), 2 + (1 + tools) * steps)
                self.assertEqual(model.tool_turn('wide', steps, tools), 1 + (1 + tools) * steps)


class Patch(unittest.TestCase):
    NAMES = ('src/index.ts', 'tests/session-checkpoint-policy.spec.ts', 'README.md')

    def run_patch(self, root, *flags):
        return subprocess.run(['patch', '-p1', '--fuzz=0', '--batch', '--no-backup-if-mismatch', *flags,
                               '-i', str(HERE/'checkpoint.patch')], cwd=root, capture_output=True, text=True)

    def test_applies_and_reverses(self):
        with tempfile.TemporaryDirectory() as tmp:
            before = {}
            for name in self.NAMES:
                path = Path(tmp)/PACKAGE/name
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(APP/PACKAGE/name, path)
                before[path] = path.read_bytes()
            done = self.run_patch(tmp)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            source = (Path(tmp)/PACKAGE/'src/index.ts').read_text()
            # The model's staged() mirrors exactly these conditions.
            for text in ('if (step === 1 || messages.length > 0) {', "accepted = decision.kind === 'enter'",
                         'if (!accepted) await ctx.sessions.flush(agent.session)'):
                self.assertEqual(source.count(text), 1)
            self.assertEqual(source.count('ctx.sessions.flush('), 4)
            done = self.run_patch(tmp, '--reverse')
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            for path, data in before.items():
                self.assertEqual(path.read_bytes(), data)


if __name__ == '__main__':
    unittest.main()
