#!/usr/bin/python3 -IB
"""Offline checks of the 79-clk1 evidence reader, using stock 79 and fabricated VM results."""
import json
from pathlib import Path
import sys
import unittest as u

sys.path.insert(0,str(Path(__file__).resolve().parent))
import guest as g
import receipt
import tree,boardproof,build


class Early(u.TestCase):
    def test_modules(self):
        _,table=g.control()
        raw=(g.CONTROL/'efi/aurora/eye79/initramfs.cpio.gz').read_bytes()
        expected={p:table[p] for p in g.FILES}
        self.assertEqual(g.root_modules(raw,g.STOCK,table),expected)
        with self.assertRaises(ValueError):g.root_modules(raw,g.REL,table)
        for p in g.FILES:
            wrong={**table,p:'a'*64}
            with self.subTest(path=p),self.assertRaises(ValueError):g.root_modules(raw,g.STOCK,wrong)

    def test_modulelist(self):
        expected=receipt.expected_modules()
        self.assertEqual(len(expected),2009)
        self.assertTrue(set(g.FILES)<=expected)
        self.assertNotIn('extra/apfs.ko',expected)

    def test_vm(self):
        data=json.loads((tree.ROOT/'bootlab/logs/eye79-bu9vy7cb/proof.json').read_bytes())
        a,b,c=data['trials']
        for row in (a,b,c):
            pins=g.vm.CANDIDATES[row['key']]
            action=row['action']
            g.verify_trial(row,pins,action)
            for k,v in [('kernel_gz','a'*64),('initramfs','a'*64),('action','unknown'),
                        ('peak_C',72),('seconds',1000),('release',g.REL),('line',''),('witness',[])]:
                with self.subTest(k=k),self.assertRaises(ValueError):
                    g.verify_trial({**row,k:v},pins,action)
        with self.assertRaises(ValueError):
            g.verify_trial({**a,'witness':a['witness'][1:]},g.vm.CANDIDATES['eye79'],'stage')

    def test_metadata(self):
        table={k:'e'*64 for k in receipt.expected_modules()}
        table.update({'dtbs/'+tree.BOARD:boardproof.SIGNAL,'config':boardproof.CONFIG,'vmlinuz':'c'*64})
        pub=b'public'
        audit=dict(status='offline only, hardware unqualified',release=g.REL,verified=2009,
                   files=table,source_inputs=tree.INPUTS_SHA,certificate_sha256=g.digest(pub),
                   excluded=['extra/apfs.ko'],verdicts=dict(on_device_boot=False,idle_power_measured=False))
        local=dict(kind='local-build',variant='full',signed_by_upstream=False,base_release=g.STOCK,
                   base_package_sha256=tree.PACKAGE,source='https://github.com/aurora-silicon/linux',
                   source_commit=tree.BASE,source_sha256=tree.ARCHIVE,bindgen_sha256=build.GENERATOR,
                   modules=2009,patches=[dict(file=tree.PATCH.name,sha256=tree.PATCH_SHA)],
                   config_sha256=boardproof.CONFIG,base_config_sha256=tree.CONFIG,
                   image_sha256='c'*64,dtb_sha256=boardproof.SIGNAL,builder='J716c native, clang fixture')
        receipt.metadata(local,audit,table,pub)
        for origin in (audit,local):
            for k in origin:
                broken={**origin,k:None}
                with self.subTest(k=k),self.assertRaises(ValueError):
                    receipt.metadata(broken if origin is local else local,
                                     broken if origin is audit else audit,table,pub)
        with self.assertRaises(ValueError):
            receipt.metadata({**local,'signed_by_upstream':0},audit,table,pub)
        with self.assertRaises(ValueError):receipt.metadata(local,audit,table,b'changed')


if __name__=='__main__':u.main()
