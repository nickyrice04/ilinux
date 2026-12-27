"""Minimal private files and mock sysfs only. No app, media bytes or device access."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bridge import admission as a
import gate

R79='7.3.0-1-79-ARCH'
F='prores-encode'
PIN=gate.TOOLS[F]


class Records(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory(dir='/tmp')))
        self.folder=self.root/'receipts'
        self.module=self.root/'usr/lib/modules'/R79/a.FEATURES[F]['module']
        self.module.parent.mkdir(parents=True)
        self.module.write_bytes(b'fixture')
        self.rows=[dict(name=k,ok=True,count=12,delta=12) for k in a.REQUIRED[F]]
        self.path=self.issue()
        self.body=self.path.read_bytes()

    def issue(self, **kw):
        options=dict(feature=F,release=R79,tool_sha256=PIN,checks=self.rows,slot='fixture',
                     root=self.root,records=self.folder)
        options.update(kw)
        return a.write_record(**options)

    def decision(self, tool=PIN):
        return a.check_record(F,R79,tool,self.root,self.folder)

    def test_exact_record(self):
        self.assertTrue(self.decision())
        self.assertFalse(self.decision(None))
        self.assertFalse(self.decision('0'*64))
        with self.assertRaises(FileExistsError):self.issue()
        self.assertEqual(self.path.read_bytes(),self.body)
        self.assertEqual(list(self.folder.iterdir()),[self.path])
        self.module.write_bytes(b'updated fixture')
        self.assertFalse(self.decision())

    def test_negative_records(self):
        for field,values in dict(slot=['','short','-forged','with space','a'*65,False],
                                 checks=[True,{},['ok'],[dict(name='synthetic',ok=True)],
                                         self.rows[1:],self.rows[::-1],self.rows+[self.rows[0]],
                                         [dict(v,ok=1) for v in self.rows],
                                         [dict(v,delta=True) for v in self.rows],
                                         [dict(v,delta=0) for v in self.rows]]).items():
            for value in values:
                with self.subTest(field=field,value=value):
                    rec=json.loads(self.body)
                    rec[field]=value
                    self.path.write_text(json.dumps(rec))
                    self.assertFalse(self.decision())
                    with self.assertRaises(ValueError):self.issue(**{field:value})
        for extra in ({'slot':'override'}, {'checks':[]}, {'result':'pass'}):
            with self.assertRaises(ValueError): self.issue(extra=extra)

    def test_unsafe_record_input(self):
        for val in [b'',b'[1]',b'null',b'{"checks":[],'+self.body[1:],b'NaN',b'['*2000+b']'*2000]:
            self.path.write_bytes(val)
            self.assertFalse(self.decision())
        self.path.write_bytes(self.body)
        with patch.object(a,'MAX_RECORD',8),patch.object(os,'open',side_effect=AssertionError('unbounded read')):
            self.assertFalse(self.decision())
        self.path.chmod(0o644)
        self.assertFalse(self.decision())
        self.path.chmod(0o600)
        self.folder.chmod(0o755)
        self.assertFalse(self.decision())
        self.folder.chmod(0o700)
        twin=self.folder/'other'
        self.path.rename(twin)
        for link in (self.path.hardlink_to,self.path.symlink_to):
            link(twin)
            self.assertFalse(self.decision())
            self.path.unlink()
        os.mkfifo(self.path)
        self.assertFalse(self.decision())

    def test_speaker_protection(self):
        self.assertTrue(a.speakers_locked(self.root))
        parameter=self.root/a.UNLOCK.lstrip('/')
        parameter.parent.mkdir(parents=True)
        self.assertFalse(a.speakers_locked(self.root))
        for v,expect in ((b'',False),(b'1',False),(b'unknown',False),(b'0\n',True)):
            parameter.write_bytes(v)
            self.assertEqual(a.speakers_locked(self.root),expect)
        compat=self.root/'proc/device-tree/compatible'
        compat.parent.mkdir(parents=True)
        compat.write_bytes(a.BOARD+b'\0')
        self.assertEqual(gate.explain(['avd-decode'],self.root,R79,self.folder)[1],2)
        with patch.object(Path,'open',side_effect=PermissionError):
            self.assertFalse(a.speakers_locked(self.root))

    def test_exact_checks_per_feature(self):
        for feature,names in a.REQUIRED.items():
            rows=[dict(name=k,ok=True,frames=24 if feature=='avd-decode' else 12,
                       delta=12,count=12) for k in names]
            with self.subTest(feature=feature):
                self.assertTrue(a.passing(feature,rows))
                for i in range(len(rows)):
                    for r in [rows[:i]+rows[i+1:],rows[:i]+[dict(rows[i],ok=False)]+rows[i+1:]]:
                        self.assertFalse(a.passing(feature,r))

if __name__=='__main__':
    unittest.main()
