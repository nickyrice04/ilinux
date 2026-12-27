#!/usr/bin/python3 -IB
"""Exercise the local evidence rules without running a VM or accessing a device."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
sys.path.insert(0,str(Path(__file__).resolve().parent))
import receipts as r
import rehearse
from ktrial.common import Refused


class Matched(unittest.TestCase):
    def setUp(self):
        self.slot,self.policy='eye58d','guarded'
        self.tool='01c6c0a723068349384992232a3affbc9f2299429c5d0c5ed3d9f775aff096c7'
        self.path,self.plan,self.file,self.receipt=r.find(self.slot,self.policy,self.tool,r.KERNEL)
        self.bundle=self.plan['bundle']['bundle_json_sha256']

    def test_earlier(self):
        for s,p in r.SLOTS[:5]:r.find(s,p,self.tool,r.KERNEL)

    def test_identity(self):
        with self.assertRaisesRegex(ValueError,'rehearsal'):
            r.find(self.slot,self.policy,'a'*64,r.KERNEL)
        with self.assertRaisesRegex(ValueError,'identity'):r.find('eye84','plain',self.tool,r.KERNEL)
        with self.assertRaisesRegex(ValueError,'identity'):r.find('eye58d','plain',self.tool,r.KERNEL)

    def test_receipts(self):
        for fields in [('ok',),('verify_boot','rows',1,1),('verify_boot','verdict'),
                       ('plan',),('policy',),('world',),('efi_restored_exactly',),
                       ('root_restored_exactly_except_journal',),('steps',5,'state'),('steps',0,'step')]:
            receipt=copy.deepcopy(self.receipt)
            sub=receipt
            for k in fields[:-1]:sub=sub[k]
            sub[fields[-1]]='mixed'
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                r.validate(self.plan,receipt,self.slot,self.policy,self.tool,self.bundle)

    def test_digest(self):
        with self.assertRaisesRegex(ValueError,'bundle'):
            r.validate(self.plan,self.receipt,self.slot,self.policy,self.tool,'b'*64)
        plan=copy.deepcopy(self.plan)
        plan['expect']['cmdline_words'].append('extra')
        with self.assertRaises(Refused):
            r.validate(plan,self.receipt,self.slot,self.policy,self.tool,self.bundle)

    def test_format_transition(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for k in ('plans','evidence'):(root/k).mkdir()
            (root/'plans'/self.path.name).write_bytes(self.path.read_bytes())
            old=root/'evidence'/self.file.name
            new=old.with_name(old.stem+'-'+self.plan['id'][:12]+'.json')
            find=lambda:r.find(self.slot,self.policy,self.tool,root)
            with self.assertRaisesRegex(ValueError,'ambiguous'):find()
            new.write_bytes(self.file.read_bytes())
            self.assertEqual(find()[2],new)
            old.write_bytes(new.read_bytes())
            with self.assertRaisesRegex(ValueError,'ambiguous'):find()

    def test_unsafe_action(self):
        with mock.patch.object(rehearse.sp,'run') as run:
            for action in ('arm','status','install','rollback'):
                with self.assertRaises(ValueError):rehearse.run(r.HERE,action)
            with self.assertRaises(ValueError):rehearse.run(r.HERE,'plan','--live')
            run.assert_not_called()


if __name__=='__main__':unittest.main()
