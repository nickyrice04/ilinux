#!/usr/bin/python3 -IB
"""Check composition, kernel feature gates, packaging and isolation without real hardware tests."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest as u
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import series
import build
import evidence
import tree
import sources
import boardproof


class Port(u.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(dir='/dev/shm')
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)

    def test_repeat(self):
        doc,body=series.build()
        self.assertEqual(doc,tree.PATCH.read_bytes())
        self.assertEqual(body,(tree.DATA/'port.json').read_bytes())
        self.assertEqual([r['pr'] for r in tree.records()],[6510]*4+[6511]*5+[6512])

    def test_overlap(self):
        source=(tree.DATA/'overlap'/series.TEST).read_bytes()
        merged=series.union(source)
        self.assertEqual(sources.blob(merged),next(x for x in tree.records() if x['path']==series.TEST)['result'])
        for s in (source.replace(b'||||||| parent\n',b'||||||| parent\ntest\n',1),
                  source.replace(series.INSERTIONS[1],b'wrong',1),
                  source.replace(b'<<<<<<< release79\n',b'',1)):
            with self.assertRaises(ValueError):series.union(s)

    def test_roundtrip(self):
        for record in tree.records():
            path=self.root/record['path']
            path.parent.mkdir(exist_ok=True,parents=True)
            path.write_bytes(series.data(record['base']))
        tree.check_tree(self.root,'base')
        cmds=['/usr/bin/git','apply','--whitespace=error-all']
        for extra in (['--check'],[],['-R','--check'],['-R']):
            sp.run(cmds+extra+[tree.PATCH],cwd=self.root,env=tree.SAFE,stdin=sp.DEVNULL,check=True)
            if '--check' not in extra:tree.check_tree(self.root,'base' if extra else 'result')
        path.write_bytes(path.read_bytes()+b'\n')
        with self.assertRaises(ValueError):tree.check_tree(self.root,'base')

    def test_config(self):
        f=self.root/'.config'
        raw=build.desired()
        f.write_bytes(raw)
        self.assertEqual(set(build.validate(f)),{'LOCALVERSION'})
        for k in build.LOOKUP+build.MODULES:
            orig=b'CONFIG_'+k.encode()+b'='
            f.write_bytes(raw.replace(orig,b'CONFIG_MISSING_'))
            with self.assertRaises(ValueError):build.validate(f)
        for extra in (raw.replace(b'-clk1-ARCH',b'-ARCH'),raw+b'\nCONFIG_TEST=y\n'):
            f.write_bytes(extra)
            with self.assertRaises(ValueError):build.validate(f)

    def test_scratch(self):
        with self.assertRaises(ValueError):tree.private(self.root)
        with tempfile.TemporaryDirectory(prefix='eyelinux-clk79-',dir='/dev/shm') as folder:
            p=Path(folder)
            (p/'input').write_text(tree.BASE+'\n')
            tree.private(p)
            (p/'stage').symlink_to(self.root)
            with self.assertRaises(ValueError):tree.private(p)

    def test_scope(self):
        (self.root/'linux').mkdir()
        for child in ('out','tmp','home'):(self.root/child).mkdir()
        cmd=build.wrapped(self.root,['/usr/bin/true'])
        self.assertIn('--unshare-all',cmd)
        self.assertNotIn('--share-net',cmd)
        self.assertNotIn('--dev-bind',cmd)
        for i,item in enumerate(cmd):
            if item=='--bind':self.assertTrue(Path(cmd[i+1]).is_relative_to(self.root))
        with self.assertRaises(ValueError):build.wrapped(self.root,[],Path('/usr'))

    def test_inventory(self):
        p=self.root/'config'
        p.write_bytes(b'example')
        self.assertEqual(evidence.inventory(self.root),{'config':tree.sha(p)})
        for k in ('signing_key.pem','certs/signing_key.pem','build','extra/apfs.ko'):
            bad=self.root/k
            bad.parent.mkdir(exist_ok=True)
            bad.write_bytes(b'test')
            with self.assertRaises(ValueError):evidence.inventory(self.root)
            bad.unlink()
        (self.root/'vmlinuz').symlink_to(p)
        with self.assertRaises(ValueError):evidence.inventory(self.root)

    def test_unreviewed(self):
        for key in ('PATCH_SHA','INPUTS_SHA'):
            with patch.object(tree,key,'0'*64),self.assertRaises(ValueError):tree.records()

    def test_boards(self):
        control=(tree.ORIGIN/'dtbs'/tree.BOARD).read_bytes()
        local=(boardproof.PREPARED/tree.BOARD).read_bytes()
        boardproof.qualify(control,local)
        for a,b in ((local,control),(control,control),(local,local),
                    (control[:-1],local),(control,local+b'x')):
            with self.assertRaises(ValueError):boardproof.qualify(a,b)
        with patch.object(boardproof,'CONFIG','0'*64),self.assertRaises(ValueError):
            boardproof.qualify(control,local)


if __name__=='__main__':u.main()
