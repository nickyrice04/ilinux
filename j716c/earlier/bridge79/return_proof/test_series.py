"""Replay archived transcripts with synthetic observations. No hardware access."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from return_proof import series as api
import test_screening as data
from return_proof.test_proof import RAW, STATUS, PLAN, SPENT, OURS

c, s, p = api.observations, api.screening, api.proof
CHALLENGE = 'd'*64


class Series(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        mocks = (patch.object(c, 'RECORDS', self.folder/'obs'),
                 patch.object(data, 'SUITE', c.tools()), patch.object(c, 'run', side_effect=AssertionError),
                 patch.object(c, 'machine', side_effect=AssertionError))
        for m in mocks:
            self.addCleanup(m.stop)
            m.start()
        self.base = data.fixture()
        self.trial = data.fixture('79', self.base, 'b')
        self.back = data.fixture('58', self.base, 'c', self.trial)
        c.RECORDS.mkdir(mode=0o700)
        for obj in (self.base, self.trial, self.back):
            self.store(obj)
        self.key = c.token(self.back)
        self.binding = self.capture()

    def store(self, obj):
        path = c.RECORDS/(c.token(obj)+'.json')
        path.write_bytes(s.encoded(obj))
        path.chmod(0o400)
        return path

    def capture(self, **kw):
        params = dict(boot_before=self.back['boot'], boot_after=self.back['boot'],
                      trial_boot=self.trial['boot'], challenge=CHALLENGE, times=(60,61.25,63,64.2))
        return p.bind(RAW, STATUS, **{**params, **kw})

    def expect(self, code, reason, **kw):
        params = dict(key=self.key, raw=RAW, status=STATUS, binding=self.binding,
                      challenge=CHALLENGE, plan=PLAN)
        rc, report = api.check(**{**params, **kw})
        self.assertEqual((rc, report['reason']), (code, reason), report)
        self.assertIs(report['approval'],False)
        self.assertIs(report['present_state'],False)
        for text in (self.key, CHALLENGE, self.trial['boot'], 'PRIVATE'):
            self.assertNotIn(text, json.dumps(report))

    def test_three_distinct_boots(self):
        self.expect(0,'return-and-trial-linked')

    def test_unrelated_trial_even_if_single_record_passes(self):
        for trial in ('e'*64, self.base['boot']):
            binding = self.capture(trial_boot=trial)
            self.assertEqual(p.verify(RAW,STATUS,PLAN,binding,self.back['boot'],CHALLENGE)[0], 0)
            self.expect(2,'trial-boot',binding=binding)

    def test_unrelated_return(self):
        self.expect(2,'capture',binding=self.capture(boot_before='e'*64,boot_after='e'*64))

    def test_challenge(self):
        self.expect(2,'capture',challenge='f'*64)
        for ch in (self.key[3:], self.back['boot'], self.trial['boot'], self.base['boot'], p.PLAN_SHA):
            self.expect(2,'challenge-reuses-id',challenge=ch,binding=self.capture(challenge=ch))

    def test_capture_must_precede_return_checks(self):
        end = self.back['start']
        for dt, rc in ((0,0), (0.01,2)):
            binding = self.capture(times=(end-20,end-19,end-1,end+dt))
            self.expect(rc,'capture-after-observation' if rc else 'return-and-trial-linked',binding=binding)

    def test_missing_series_or_nonreturn(self):
        for bad in (c.token(self.trial),c.token(self.base), '58-'+'f'*64, '../PRIVATE', None):
            self.expect(2, 'observation-series', key=bad)
        (c.RECORDS/(c.token(self.trial)+'.json')).unlink()
        self.expect(2, 'observation-series')

    def test_wrong_suite_or_reused_boot(self):
        for edits in (dict(suite='e'*64),dict(boot=self.base['boot']),dict(boot=self.trial['boot']),
                      dict(after_trial=None),dict(reference='f'*64),dict(reference=c.token(self.trial)[3:])):
            row={**self.back,**edits}
            self.store(row)
            self.expect(2, 'observation-series',key=c.token(row))

    def test_different_reference_still_present(self):
        alternate = data.fixture(boot='f')
        self.store(alternate)
        row={**self.back,'reference':c.token(alternate)[3:]}
        self.store(row)
        self.expect(2,'observation-series',key=c.token(row))

    def test_updated_stack(self):
        row=data.fixture('58',self.base,'c',self.trial)
        row['lanes']['graphics']['userspace_fingerprint']='f'*64
        self.store(row)
        self.expect(2, 'observation-series', key=c.token(row))

    def test_tampered_observation(self):
        path=c.RECORDS/(c.token(self.trial)+'.json')
        path.chmod(0o600)
        self.expect(2,'observation-series')
        path.write_bytes(s.encoded(self.trial)+b' ')
        path.chmod(0o400)
        self.expect(2,'observation-series')

    def test_bad_binding(self):
        for bad in (None, b'', b'x'*(p.MAX+1)):
            self.expect(2,'missing-capture',binding=bad)
        for bad in (b'PRIVATE', b'\xff', self.binding.replace(b'{',b'{"trial_boot": "PRIVATE",',1),
                    self.binding.replace(b'61.25', b'NaN'), self.binding.replace(b'61.25', b'59.25')):
            self.expect(2,'capture',binding=bad)

    def test_bad_transcript_beats_missing_capture(self):
        armed=STATUS.replace(SPENT,b'marker: armed '+OURS+b' (this trial)')
        self.expect(1,'transcripts',status=armed,binding=None,key=None)
        self.expect(2,'transcripts',raw=RAW[:-1])
        self.expect(2,'transcripts',plan=PLAN+b' ')

    def test_cli_private_files(self):
        args = ['--return-key',self.key,'--challenge',CHALLENGE]
        for label,raw in (('raw',RAW), ('status',STATUS), ('binding',self.binding)):
            f=self.folder/label
            f.write_bytes(raw)
            f.chmod(0o600)
            args.extend(['--'+label, str(f)])
        def cli(rc):
            out=io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(api.main(args),rc)
            self.assertFalse(json.loads(out.getvalue())['approval'])
            self.assertNotIn(str(self.folder),out.getvalue())
        cli(0)
        link=self.folder/'PRIVATE'
        link.symlink_to(self.folder/'binding')
        args[-1]=str(link)
        cli(2)
        args.append('--PRIVATE')
        cli(2)


if __name__=='__main__':
    unittest.main()
