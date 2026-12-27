"""Fast, model-independent checks of receipt validation and the terminal boundary."""
import contextlib,io,os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'qwen'))
import worker,verified,service

class Stub:
    def __init__(self,sequence,finite=True):
        self.seq=iter(sequence)
        self.finite=finite
        self.rows=[]
        self.resets=0
    def reset(self):self.resets+=1
    def forward(self,rows):self.rows.extend(rows);return next(self.seq)
    def eval(self,*args):pass
    def argmax(self,v,axis=-1):
        class Index:
            @staticmethod
            def item():return v
        return Index()
    def isfinite(self,v):return self.finite
    def all(self,v):return self.argmax(v)
class Codec:
    _bytes=[b'\xe2',b'\x82',b'\xac',b'\x1b[31m',b'4',b'2',b'\x07\xc2\x9b\n']
    def decode(self,ids):return b''.join(self._bytes[i] for i in ids).decode('utf-8','replace')

class TextTests(unittest.TestCase):
    def test_prompt_and_stop(self):
        stub=Stub([4,5,248046,1])
        with contextlib.redirect_stdout(io.StringIO()):
            worker.answer(stub,stub,Codec(),[7,8,9],10,True)
        self.assertEqual(stub.rows,[[7,8,9],[4],[5]])
        self.assertEqual(stub.resets,2)
    def test_safe_utf8(self):
        stub=Stub([0,1,2,3,6,248044])
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            worker.answer(stub,stub,Codec(),[1],10)
        self.assertEqual(out.getvalue(),'€[31m\n\n')
        self.assertEqual(worker.printable('a\u202ex\x00\x1f'),'ax')
    def test_incomplete(self):
        stub=Stub([4,5])
        with self.assertRaises(ValueError):
            worker.answer(stub,stub,Codec(),[7],2,True)
        self.assertEqual(stub.resets,2)
    def test_bad_logits(self):
        for stub in (Stub([4],False),Stub([-1]),Stub([248320])):
            with self.assertRaises(ValueError):list(worker.tokens(stub,stub,[2],1))
            self.assertEqual(stub.resets,2)
    def test_environment(self):
        for mode in ('cpu','gpu'):
            e=service.environment(mode,Path.home())
            self.assertFalse({'HF_TOKEN','LD_PRELOAD','LD_LIBRARY_PATH','PYTHONPATH','SSH_AUTH_SOCK'}&e.keys())
            self.assertEqual(e['HF_HUB_OFFLINE'],'1')
            self.assertEqual('VK_DRIVER_FILES' in e,mode=='gpu')
    def test_snapshot(self):
        manifest={'files':{'f':{'bytes':2}}}
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            f=folder/'f'
            f.write_bytes(b'12')
            with self.assertRaises(ValueError):verified.snapshot(folder,manifest)
            f.chmod(0o400)
            start=verified.snapshot(folder,manifest)
            f.chmod(0o600)
            f.write_bytes(b'23')
            f.chmod(0o400)
            self.assertNotEqual(start,verified.snapshot(folder,manifest))
            f.rename(folder/'other')
            f.symlink_to('other')
            with self.assertRaises(ValueError):verified.snapshot(folder,manifest)
            (folder/'other').unlink()
            with self.assertRaises(ValueError):verified.snapshot(folder,manifest)
    def test_manifest(self):
        m=verified.header()
        self.assertEqual(sum(v['bytes'] for v in m['files'].values()),62059263408)
if __name__=='__main__':unittest.main()
