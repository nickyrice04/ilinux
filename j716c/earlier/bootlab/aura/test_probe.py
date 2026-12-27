#!/usr/bin/python3 -IB
"""Synthetic GPT geometry and marker expectations. No device or workload access."""
import binascii
import struct
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import probe as p


class Selector(unittest.TestCase):
    def test_gpt(self):
        g=p.gpt
        disk=p.table(g.ID)
        self.assertEqual(len(disk),5)
        self.assertEqual(disk[0][510:512],b'\x55\xaa')
        self.assertEqual(disk[2],disk[p.SECTORS-1-g.BLOCKS])
        for i in [1,p.SECTORS-1]:
            h=disk[i]
            _,_,n,crc,_,here,there,start,end,_,entries,count,stride,h2=struct.unpack_from(g.HEADER,h)
            self.assertEqual((here,there),(i,p.SECTORS-i))
            self.assertLessEqual(start,p.FIRST)
            self.assertGreaterEqual(end,p.FIRST+p.SIZE//p.BS-1)
            self.assertEqual(len(disk[entries]),count*stride)
            self.assertEqual(h2,binascii.crc32(disk[entries]))
            h0=bytearray(h[:n])
            struct.pack_into('<I',h0,16,0)
            self.assertEqual(crc,binascii.crc32(h0))
            a,b,c,d,*_=struct.unpack_from(g.ROW,disk[entries])
            self.assertEqual((a,b),(g.guid(p.TYPE),g.guid(g.ID)))
            self.assertEqual((d-c+1)*p.BS,p.SIZE)

    def setUp(self):
        self.cases=dict(p.scenes({'marker':'aurora/stage2-eye58d.bin'}))
        self.path='aurora/stage2-eye58d.bin'

    def run_case(self,kind='armed',fault='normal'):
        return p.predicted(kind,self.cases[kind],fault)

    def test_nominal(self):
        self.assertEqual(self.run_case(),[(self.path,1,1,1,1),('',0,0,0,1),('',0,0,0,1)])

    def test_failed_spend(self):
        for fault in ['lost','changed','write','flush']:
            with self.subTest(fault=fault):
                a,b,c=self.run_case(fault=fault)
                self.assertEqual((a[0],a[-1],b[0],c[0]),('',0,self.path,''))

    def test_failed_readback(self):
        for fault in ['wrong','verify']:
            a,b,c=self.run_case(fault=fault)
            self.assertEqual((a[0],a[-1],b[0],c[0]),('',1,'',''))

    def test_later_stage(self):
        a,b,c=self.run_case('later-stage')
        self.assertEqual((a[1],b[0],c[0]),(0,self.path,''))

    def test_sizes(self):
        self.assertEqual(self.run_case('padded')[0][0],self.path)
        self.assertEqual(self.run_case('oversized')[0][1],0)

    def test_absent_or_bad(self):
        for name in ['absent','spent','tiny','unterminated','crlf','utf8','semicolon','dot']:
            with self.subTest(case=name):
                self.assertEqual(self.run_case(name),[('',0,0,0,0)]*3)

    def test_valid_but_unavailable_target(self):
        for name in ['long-name','missing']:
            a,b,c=self.run_case(name)
            self.assertEqual((a[0],a[1],a[-1],b[0],c[0]),('',1,1,'',''))


if __name__=='__main__':unittest.main()
