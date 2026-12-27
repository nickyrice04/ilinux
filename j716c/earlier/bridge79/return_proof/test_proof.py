"""Offline tests on the historic build 79 return pair and small in-memory changes to it."""
import ast
import contextlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import proof

LOGS = HERE.parents[1]/'logs/trial79-HdlAwfhy'
RAW_FILE, STATUS_FILE = LOGS/'returned-raw-1797874987.log', LOGS/'returned-status-1797874989.log'
RAW, STATUS, PLAN = (proof.read_file(p) for p in (RAW_FILE, STATUS_FILE, proof.PLAN))
OURS = b'aurora/stage2-eye79.bin'
SPENT = b'marker: spent '+OURS+b' (this trial)'
BOOT, TRIAL, CHALLENGE = 'a'*64, 'b'*64, 'c'*64
NOTE = b'note: still armed after a restart: Stage 1 did not take the marker (SECRET)\n'
ARMED_ROWS = (b'  OK    raw ESP: marker data on a 4 KiB block cluster 9 at partition byte 4096, 4096-byte clusters\n'
              b"  OK    raw ESP: marker armed for this trial b'armed'\n")


def change(data, *pairs):
    for old, new in pairs:
        assert data.count(old) == 1, old
        data = data.replace(old, new)
    return data


def check(raw=RAW, status=STATUS, plan=PLAN, **fresh):
    code, result = proof.verify(raw, status, plan, **fresh)
    assert 'SECRET' not in json.dumps(result) and result['approval'] is result['present_state'] is False
    return code, set(result['findings'])


def capture(raw=RAW, status=STATUS, **changes):
    values = dict(boot_before=BOOT, boot_after=BOOT, trial_boot=TRIAL, challenge=CHALLENGE, times=[70, 75, 76, 78.5])
    return proof.bind(raw, status, **{**values, **changes})


class Archive(unittest.TestCase):
    def test_historic_pair(self):
        code, result = proof.verify(RAW, STATUS, PLAN)
        self.assertEqual((code, result['result'], result['scope'], result['findings']), (0, 'return-recorded', 'archive', {}))
        self.assertEqual([proof.digest(RAW)[:16], proof.digest(STATUS)[:16]], ['005f4fa6e85a230b', '531d1816140fb129'])
        self.assertEqual(check(plan=PLAN+b' '), (2, {'plan-changed'}))

    def test_status_contradictions(self):
        for old, new, codes in (
                (SPENT, b'marker: spent aurora/stage2-eye84.bin', {'wrong-slot'}),
                (SPENT, b'marker: armed aurora/stage2-eye84.bin', {'wrong-slot'}),
                (SPENT, b'marker: armed '+OURS+b' (this trial)', {'armed'}),
                (SPENT, b'marker: absent ', {'not-spent'}), (SPENT, b'marker: unrecognized ', {'not-spent'}),
                (b'running: default', b'running: trial', {'trial-running'}), (b'running: default', b'running: other', {'not-default'}),
                (b'modules: complete', b'modules: partial', {'modules-changed'}),
                (b'Stage 2 unchanged: True', b'Stage 2 unchanged: False', {'default-changed'}),
                (b'v10 payload unchanged: True', b'v10 payload unchanged: False', {'fallback-changed'}),
                (b'temp file: False', b'temp file: True', {'leftover'}),
                (OURS+b': expected', OURS+b': unexpected', {'payload-changed'}),
                (OURS+b': expected\n', OURS+b': expected\nproblem: SECRET: name\n', {'reported-problem'}),
                (OURS+b': expected\n', OURS+b': expected\nefi '+OURS+b'.ktrial-tmp: tmp\n', {'leftover'})):
            with self.subTest(new):
                self.assertEqual(check(status=change(STATUS, (old, new))), (1, codes))

    def test_raw_contradictions(self):
        for old, new, codes in (
                (b'  OK    raw ESP: this', b'  BLOCK raw ESP: this', {'broken-volume'}),
                (b'entry) ok', b'entry) SECRET: 2 entries match on the raw ESP (ambiguous)', {'broken-volume'}),
                (b' '*14+b'aura-try', b' '*14+b'none', {'marker-count'}),     # ktrial itself prints OK and exits 0 here.
                (b' '*14+b'aura-try', b' '*14+b'aura-try, AURA-TRY', {'marker-count'}),
                (b'0449c2c5e110719b', b'0449c2c5e110719c', {'default-changed'}),
                (b'14398093', b'14398092', {'payload-changed'}), (b'f2f07b17f40f9f50', b'0'*16, {'payload-changed'}),
                (b'  OK    raw ESP: aurora/stage2', b'  WARN  raw ESP: aurora/stage2', {'payload-changed'})):
            with self.subTest(new):
                self.assertEqual(check(raw=change(RAW, (old, new))), (1, codes))

    def test_armed_deferred_and_other_states(self):
        rows = RAW.splitlines(True)
        def pair(state, marker=SPENT, end=b''):
            head = rows[0].replace(b'consumed', state)
            body = rows[1:3] + [ARMED_ROWS]*(state == b'armed') + (rows[3:4] if state == b'clean' else rows[3:])
            return dict(raw=head+b''.join(body), status=change(STATUS, (b'consumed', state), (SPENT, marker))+end)
        armed = SPENT.replace(b'spent', b'armed')
        self.assertEqual(check(**pair(b'armed', armed)), (1, {'armed'}))
        self.assertEqual(check(**pair(b'armed', armed, NOTE)), (1, {'armed', 'deferred'}))
        self.assertEqual(check(**pair(b'staged', b'marker: absent ')), (1, {'not-spent'}))
        self.assertEqual(check(**pair(b'clean')), (1, {'unexpected-state'}))
        self.assertEqual(check(**pair(b'trial-running')), (1, {'trial-running'}))
        # A late or mixed capture. The recorded armed request outranks the disagreement.
        self.assertEqual(check(status=pair(b'armed', armed)['status']), (1, {'armed', 'pair-disagrees'}))
        self.assertEqual(check(raw=RAW[:40], status=pair(b'armed', armed)['status']), (1, {'armed', 'malformed'}))

    def test_rows_missing_repeated_swapped(self):
        for name, data in (('raw', RAW), ('status', STATUS)):
            rows = data.splitlines(True)
            for i in range(len(rows)):
                with self.subTest(name, row=i):
                    self.assertEqual(check(**{name: b''.join(rows[:i]+rows[i+1:])})[0], 2)
                    self.assertEqual(check(**{name: b''.join(rows[:i+1]+rows[i:])})[0], 2)
                    if i:
                        self.assertEqual(check(**{name: b''.join(rows[:i-1]+[rows[i], rows[i-1]]+rows[i+1:])})[0], 2)
        rows = STATUS.splitlines(True)
        self.assertEqual(check(status=b''.join(rows[:-1]))[1], {'row-missing'})
        self.assertEqual(check(status=STATUS+rows[2])[1], {'row-repeated'})
        self.assertEqual(check(status=STATUS+b'approved: SECRET\n')[1], {'row-unknown'})
        self.assertEqual(check(status=STATUS+NOTE)[1], {'row-unknown'})

    def test_malformed(self):
        for data in (b'', b'\n', b'SECRET', b'\xef\xbb\xbf'+STATUS, STATUS.replace(b'\n', b'\r\n'), STATUS[:-1], STATUS+b'\n',
                     STATUS+b'\0\n', STATUS+b'\xff\n', STATUS*50, change(STATUS, (b' (this trial)', b''))):
            self.assertEqual(check(status=data)[0], 2)
        self.assertEqual(check(raw=STATUS, status=RAW)[0], 2)
        self.assertEqual(check(raw=change(RAW, (b'byte 493', b'byte 494'))), (2, {'other-volume'}))

    def test_no_single_byte_change_or_cut_passes(self):
        for name, data in (('raw', RAW), ('status', STATUS)):
            for i in range(len(data)):
                flipped = data[:i]+bytes([data[i] ^ 1])+data[i+1:]
                self.assertNotEqual(check(**{name: flipped})[0], 0, (name, i))
                self.assertNotEqual(check(**{name: data[:i]})[0], 0, (name, i))


class Fresh(unittest.TestCase):
    def test_binding(self):
        good = dict(binding=capture(), boot=BOOT, challenge=CHALLENGE)
        self.assertEqual(proof.verify(RAW, STATUS, PLAN, **good)[1]['scope'], 'bound-capture')
        doc = json.loads(good['binding'])
        def edit(**values):
            return json.dumps({**doc, **values}).encode()
        for changed, code in (
                (dict(boot='d'*64), 'binding-stale'), (dict(challenge='d'*64), 'binding-stale'),
                (dict(binding=edit(boot_after='d'*64)), 'binding-stale'), (dict(binding=edit(trial_boot=BOOT)), 'binding-stale'),
                (dict(binding=edit(plan='d'*64)), 'binding-files'), (dict(binding=capture(raw=RAW+b' ')), 'binding-files'),
                (dict(binding=edit(raw={**doc['raw'], 'end': 77})), 'binding-order'),
                (dict(binding=edit(status={**doc['status'], 'end': 370.5})), 'binding-order'),
                (dict(binding=edit(raw={**doc['raw'], 'start': float('nan')})), 'binding-malformed'),
                (dict(binding=edit(raw={**doc['raw'], 'start': 10**400})), 'binding-malformed'),
                (dict(binding=edit(raw={**doc['raw'], 'start': True})), 'binding-malformed'),
                (dict(binding=edit(note='SECRET')), 'binding-malformed'), (dict(binding=b'[]'), 'binding-malformed'),
                (dict(binding=good['binding'].replace(b'{', b'{"plan":"x",', 1)), 'binding-malformed'),
                (dict(binding=None), 'binding-malformed'), (dict(boot=None), 'binding-malformed')):
            with self.subTest(changed):
                self.assertEqual(check(**{**good, **changed}), (2, {code}))
        self.assertEqual(check(status=change(STATUS, (b'default\n', b'other\n')), **good), (1, {'not-default', 'binding-files'}))
        for bad in (dict(boot_after='d'*64), dict(times=[5, 4, 6, 7]), dict(trial_boot='SECRET')):
            self.assertRaises(proof.Stop, capture, **bad)
        self.assertEqual(proof.boot_fingerprint(b'0'*36), proof.digest(b'eye79-passive\0'+b'0'*36))
        self.assertRaises(proof.Stop, proof.boot_fingerprint, b'0'*36+b'\n')

    def run_cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            code = proof.main([str(a) for a in args])
        self.assertNotIn('SECRET', out.getvalue()+err.getvalue())
        self.assertEqual(err.getvalue(), '')
        return code, json.loads(out.getvalue())

    def test_command_line(self):
        code, result = self.run_cli('check', RAW_FILE, STATUS_FILE)
        self.assertEqual((code, result['scope']), (0, 'archive'))
        for args, finding in ((('check', '/SECRET', STATUS_FILE), 'unreadable'), (('check', HERE, STATUS_FILE), 'unreadable'),
                              (('check', RAW_FILE), 'usage'), (('SECRET',), 'usage'), ((), 'usage'),
                              (('check', RAW_FILE, STATUS_FILE, '--SECRET'), 'usage')):
            code, result = self.run_cli(*args)
            self.assertEqual((code, list(result['findings'])), (2, [finding]))
        code, record = self.run_cli('bind', RAW_FILE, STATUS_FILE, '--boot-before', BOOT, '--boot-after', BOOT,
                                    '--trial-boot', TRIAL, '--challenge', CHALLENGE, '--times', 70, 75, 76, 78.5)
        self.assertEqual((code, record), (0, json.loads(capture())))
        real, data = proof.read_file, json.dumps(record).encode()
        with patch.object(proof, 'read_file', lambda p: data if p == 'record' else real(p)):
            code, result = self.run_cli('check', RAW_FILE, STATUS_FILE, '--binding', 'record', '--boot', BOOT, '--challenge', CHALLENGE)
        self.assertEqual((code, result['scope']), (0, 'bound-capture'))
        with patch.object(proof, 'verify', side_effect=RuntimeError('SECRET')):
            self.assertEqual(self.run_cli('check', RAW_FILE, STATUS_FILE)[0], 2)

    def test_bad_type_before_open(self):
        with patch.object(proof.os, 'open', side_effect=AssertionError):
            with self.assertRaises(proof.Stop):
                proof.read_file(HERE)

    def test_substitution_or_change(self):
        for before,after in ((STATUS_FILE.stat(),RAW_FILE.stat()),(RAW_FILE.stat(),STATUS_FILE.stat())):
            with patch.object(proof.os,'fstat',side_effect=(before,after)):
                with self.assertRaises(proof.Stop):
                    proof.read_file(RAW_FILE)
        with patch.object(Path,'lstat',side_effect=(RAW_FILE.stat(),STATUS_FILE.stat())):
            with self.assertRaises(proof.Stop):
                proof.read_file(RAW_FILE)

    def test_cannot_run_or_connect(self):
        tree = ast.parse((HERE/'proof.py').read_text())
        used = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        used |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertEqual(used, {'argparse', 'hashlib', 'json', 'os', 'pathlib', 're', 'stat', 'sys'})
        calls = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and getattr(n.value, 'id', '') == 'os'}
        self.assertEqual({c for c in calls if not c.startswith('O_')}, {'open', 'fdopen', 'fstat'})


if __name__ == '__main__':
    unittest.main()
