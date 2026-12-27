"""Use synthetic boots, the real receipt readers and a fake graphics scope."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent


def deny(event, args):
    if event.startswith(('subprocess.', 'socket.', 'os.exec', 'os.system', 'os.spawn',
                         'os.posix_spawn', 'os.fork')):
        raise AssertionError('no live operations')
    if event == 'open' and isinstance(args[0], (bytes, str)):
        name = os.fsdecode(args[0])
        if name.startswith(('/dev/', '/sys/', '/run/user/')) or (
                name.startswith('/proc/') and not name.startswith('/proc/self/fd/')):
            raise AssertionError('no live reads')


if __name__ == '__main__':
    sys.addaudithook(deny)
sys.path.insert(0, str(HERE))
import visit as v
import test_screening as base
sys.path.insert(0, str(HERE/'inference'))
import test_shape_evidence as evidence
from shape import proof, s2

c, s = v.c, v.s


class Visit(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=HERE)))
        self.records = self.root/'observations'
        for obj, field, new in (
            (c,'RECORDS',self.records), (c,'tools',lambda:base.SUITE),
            (v.p,'EVIDENCE',self.root/'runs'), (s2,'RUNS',self.root/'runs'),
            (s2,'identities',lambda:evidence.ICDS), (proof,'EVIDENCE',self.root/'packed'),
            (v.p,'record',lambda run:proof.EVIDENCE/(run+'.json'))):
            self.enterContext(patch.object(obj, field, new))
        # The generic passive fixture predates the active stack. Construct
        # each link with the current stack before hashing it into the next.
        def fixture(*args):
            row = base.fixture(*args)
            row['lanes']['inference']['stack'] = proof.b.STACK
            return row
        self.fixture = fixture
        self.a = fixture()
        self.b = fixture('79', self.a, 'b')
        self.r = fixture('58', self.a, 'c', self.b)
        self.A, self.B, self.R = map(c.save, (self.a,self.b,self.r))

    def pair(self):
        evidence.make_pair(58)
        link = s2.paired(58, s2.pointer_path(58), evidence.ICDS, prior=True)
        doc = evidence.document(58, link)
        doc.update(started_uptime_s=self.a['end']+4,finished_uptime_s=self.a['end']+7)
        self.file = proof.receipt_path(link)
        with proof.reserve(link) as out:
            self.digest = proof.commit(out, self.file, doc)
        self.run = link['run']
        self.verdict = s2.RUNS/self.run/'verdict.json'
        self.seal = self.records/('pair-'+self.digest+'.json')
        v.p.binding(v.p.pair_record(self.a,self.run,self.digest,None),save=True)

    def blocked(self, mode, key):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(v.main([mode, key, '--fields']), 2)
        self.assertEqual(out.getvalue(), '')
        self.assertNotIn(key, err.getvalue())

    def test_all_roles(self):
        for size in (19,34,67):
            for mode, label, key in (('base','BASE',self.A), ('trial','TRIAL',self.B),
                                     ('return','RETURN',self.R)):
                self.assertEqual(v.resolve(mode,key[:size]),{label:key})

    def test_role_mismatch(self):
        for mode,key in (('base',self.R),('trial',self.A),('return',self.A),('reference',self.R)):
            self.blocked(mode,key)

    def test_ambiguous_or_malformed(self):
        (self.records/(self.A[:19]+'0'*48+'.json')).touch()
        self.blocked('base',self.A[:19])
        self.assertEqual(v.resolve('base',self.A),{'BASE':self.A})
        for key in (self.A[:18], self.A+'1', self.A.upper(), '../'+self.A, '58-'+'d'*64, 'latest'):
            self.blocked('base', key)

    def test_refuse_many(self):
        with patch.object(v,'LIMIT',2):
            self.blocked('base', self.A)

    def test_changed_file(self):
        file = self.records/(self.A+'.json')
        file.chmod(0o600)
        self.blocked('base', self.A)
        file.write_bytes(file.read_bytes()+b'\n')
        file.chmod(0o400)
        self.blocked('return', self.R)

    def test_link(self):
        file = self.records/(self.A+'.json')
        file.rename(self.root/'other')
        file.symlink_to(self.root/'other')
        self.blocked('trial',self.B)

    def test_wrong_ancestor(self):
        other = self.fixture('58',None,'f')
        c.save(other)
        self.blocked('return',c.save(self.fixture('58',other,'c',self.b)))
        self.blocked('trial',c.save(self.fixture('79',self.a,'a')))

    def test_obsolete_stack_is_not_a_reference(self):
        self.pair()
        old = self.fixture()
        old['lanes']['inference']['stack'] = '0'*64
        key = c.save(old)
        self.assertEqual(v.resolve('base',key),{'BASE':key})
        self.blocked('reference',key)

    def test_missing_observation_prevents_raw_recovery_alias(self):
        # No reconstruction from a different 79 result with the same firmware.
        c.save(self.fixture('79',self.a,'d'))
        (self.records/(self.B+'.json')).unlink()
        self.blocked('return', self.R)

    def test_role_is_not_silently_guessed_from_a_passive_control(self):
        other = self.fixture('58',self.a,'d')
        key = c.save(other)
        for role in ('base','reference','return'):
            self.blocked(role,key)

    def test_reference_optional_for_recovery(self):
        self.blocked('reference', self.A)
        self.assertEqual(v.resolve('trial',self.B),{'TRIAL':self.B})

    def test_output(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(v.main(['trial',self.B[:19]]),0)
        report=json.loads(out.getvalue())
        self.assertEqual(report['keys'],{'TRIAL':self.B})
        for flag in ('current_boot_checked','efi_checked','approval','comparison_checked'):
            self.assertIs(report[flag],False)

    def test_same_boot_only(self):
        self.pair()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(v.main(['reference',self.A[:19],'--fields']),0)
        self.assertEqual(out.getvalue(),self.A+' '+self.digest+'\n')
        other = c.save(self.fixture('58',None,'f'))
        self.blocked('reference',other)
        self.seal.unlink()
        self.blocked('reference',self.A)

    def test_passing_pointer_stopped_scope(self):
        self.pair()
        verdict = json.loads(self.verdict.read_bytes())
        verdict['safety_kind']='memory'
        self.verdict.write_bytes(proof.encode(verdict))
        self.blocked('reference',self.A)

    def test_passing_pointer_incomplete_watch(self):
        self.pair()
        verdict = json.loads(self.verdict.read_bytes())
        verdict['step_results']['S7']['status']='skipped'
        self.verdict.write_bytes(proof.encode(verdict))
        self.blocked('reference',self.A)

    def test_newer_attempt(self):
        self.pair()
        (s2.RUNS/'58-s2-d14-20300103-120001').mkdir()
        self.blocked('reference',self.A)

    def test_modified_packed_file(self):
        self.pair()
        self.file.chmod(0o600)
        self.blocked('reference',self.A)

    def test_change_during_read(self):
        self.pair()
        original = proof.recorded
        def changed(*a, **kw):
            doc = original(*a,**kw)
            s2.pointer_path(58).write_bytes(b'{}')
            return doc
        with patch.object(proof,'recorded',changed):
            self.blocked('reference',self.A)


if __name__ == '__main__':
    unittest.main()
