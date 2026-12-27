"""Check both GPT copies against the UEFI field layout and test the guest proof parser."""
import binascii,struct,sys,tempfile,unittest,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import gpt,run

class GPT(unittest.TestCase):
    def test_mbr(self):
        mbr=gpt.sectors()[0]
        self.assertEqual(mbr[510:512],b'\x55\xaa')
        self.assertEqual(mbr[450],0xee)
        self.assertEqual(struct.unpack_from('<II',mbr,454),(1,gpt.TOTAL-1))
    def test_both_copies(self):
        sectors=gpt.sectors()
        for index,alternate,entries in [(1,gpt.TOTAL-1,2),(gpt.TOTAL-1,1,gpt.TOTAL-5)]:
            header=sectors[index]
            self.assertEqual(header[:8],b'EFI PART')
            self.assertEqual(struct.unpack_from('<II',header,8),(0x10000,92))
            crc=binascii.crc32(header[:16]+b'\0'*4+header[20:92])
            self.assertEqual(crc,int.from_bytes(header[16:20],'little'))
            self.assertEqual(struct.unpack_from('<QQQQ',header,24),(index,alternate,6,gpt.TOTAL-6))
            self.assertEqual(struct.unpack_from('<QIII',header,72),(entries,128,128,binascii.crc32(sectors[entries])))
            self.assertEqual(str(uuid.UUID(bytes_le=bytes(sectors[entries][16:32]))),gpt.ID)
            self.assertEqual(struct.unpack_from('<QQ',sectors[entries],32),(256,57599))
    def test_sparse(self):
        with tempfile.TemporaryDirectory(dir='/dev/shm') as tmp:
            p=Path(tmp)
            with (p/'partition.raw').open('xb') as f:
                f.truncate(gpt.PARTITION)
                f.seek(65536+64)
                f.write(b'_BHRfS_M')
                f.seek(-4,2)
                f.write(b'last')
            root=gpt.create(p)
            with root.open('r+b') as f:
                f.seek(gpt.MIB+gpt.PARTITION-4)
                self.assertEqual(f.read(4),b'last')
                f.seek(gpt.SIZE-gpt.SECTOR)
                f.write(b'EYE')
            with self.assertRaises(ValueError):gpt.check(root)
    def test_refuse_links(self):
        with tempfile.TemporaryDirectory(dir='/dev/shm') as tmp:
            p=Path(tmp)
            (p/'partition.raw').symlink_to('/dev/zero')
            with self.assertRaises(ValueError):gpt.create(p)

class Guest(unittest.TestCase):
    def proof(self):
        return '\n'.join(['WITNESS root=7.3.0-1-79-ARCH page=16384 nvme=4096 subvol=@ pid=1',
                         *(f'WITNESS module={k} live signed' for k in run.NAMES),'WITNESS PASS stage'])
    def test_proof(self):
        self.assertEqual(len(run.verdict(self.proof(),'eye79','stage',0)),7)
    def test_tamper(self):
        for text in ('nvme_apple','live signed','4096','PASS stage','pid=1','subvol=@','7.3.0-1-79'):
            with self.assertRaises(RuntimeError):run.verdict(self.proof().replace(text,''),'eye79','stage',0)
    def test_unexpected_failure(self):
        for why in ('Kernel panic','BUG: x','Oops: hi','WITNESS FAIL','module verification failed','insmod btrfs failed'):
            with self.assertRaises(RuntimeError):run.verdict(self.proof()+'\n'+why,'eye79','stage',0)
        with self.assertRaises(RuntimeError):run.verdict(self.proof(),'eye79','stage',1)
    def test_recovery(self):
        with self.assertRaises(RuntimeError):run.verdict(self.proof(),'eye79','recover',0)
        with self.assertRaises(RuntimeError):run.verdict(self.proof(),'v10','stage',0)
    def test_negative(self):
        run.verdict(run.BADROOT,'eye79','negative',-15)
        for bad in (self.proof(),self.proof()+run.BADROOT,'root partition did not appear'):
            with self.assertRaises(RuntimeError):run.verdict(bad,'eye79','negative',0)
    def test_isolation(self):
        cmd=run.command(Path('/a'),'eye79','stage',Path('/b'))
        self.assertIn('--unshare-all',cmd)
        self.assertEqual(cmd[cmd.index('--bind'):cmd.index('--bind')+3],['--bind','/b','/os.raw'])
        self.assertEqual(cmd.count('--bind'),1)
        self.assertEqual(cmd[cmd.index('-net')+1],'none')
        self.assertIn('module.sig_enforce=1',cmd[-1])
        self.assertNotIn('host',cmd)
if __name__=='__main__':unittest.main()
