#!/usr/bin/python3 -IB
"""Small generated FAT images. The full VM replay is in cuts.py."""
from pathlib import Path
import os
import sys
import tempfile
import unittest
import struct

sys.path.insert(0,str(Path(__file__).resolve().parent))
import cuts as c


class Recovery(unittest.TestCase):
    def image(self,where,value):
        w=c.p.writer()
        esp=w.mkfs(where/'efi',300,'-F','32','-S','4096','-s','1')
        v=w.Writer(esp)
        try:
            if value is None:return esp,None
            return esp,v.write_file('aura-try',value)
        finally:v.close()

    def test_markers(self):
        for value,name in ((None,'absent'),(b'','empty'),(c.ARMED,'armed'),
                           (c.STALE,'stale'),(c.OLD,'spent'),(b'x','other')):
            with self.subTest(name=name),tempfile.TemporaryDirectory(dir='/dev/shm') as d:
                esp,cluster=self.image(Path(d),value)
                with esp.open('rb') as f:
                    read=lambda off,n:os.pread(f.fileno(),n,off)
                    kind,broken,sector=c.raw_view(read)
                    self.assertEqual((kind,broken),(name,False))
                    self.assertEqual(bool(sector),bool(value))
                    if value:
                        fs=c.p.Fat(read,c.SIZE)
                        self.assertEqual(c.FIRST+fs.cluster_offset(cluster)//c.BS,sector)

    def test_first_cluster_marked_free(self):
        with tempfile.TemporaryDirectory(dir='/dev/shm') as d:
            esp,cluster=self.image(Path(d),c.ARMED)
            with esp.open('r+b') as f:
                read=lambda off,n:os.pread(f.fileno(),n,off)
                base=c.raw_view(read)
                reserved=struct.unpack('<H',read(14,2))[0]
                fatsize=struct.unpack('<I',read(36,4))[0]
                for i in range(read(16,1)[0]):
                    os.pwrite(f.fileno(),bytes(4),(reserved+i*fatsize)*c.BS+cluster*4)
                self.assertEqual(c.raw_view(read),('armed',True,base[2]))

    def test_expected_files(self):
        with tempfile.TemporaryDirectory(dir='/dev/shm') as d:
            folder=Path(d)
            records=c.packet(folder,800,True,True)
            self.assertEqual(records,[[0,1,0,1,1,1,1],[1,0,0,0,0,0,1]])
            self.assertEqual((folder/'0').stat().st_size,16384)
            self.assertEqual((folder/'1').stat().st_size,8192)
            records=c.packet(folder,800,False,False)
            self.assertEqual(records,[[0]*7,[1]+[0]*6])
            self.assertEqual((folder/'1').read_bytes(),(folder/'0').read_bytes())


if __name__=='__main__':unittest.main()
