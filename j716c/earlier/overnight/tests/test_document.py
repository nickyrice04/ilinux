"""Exercise the local document boundary without MLX, trained weights, or user inputs."""
from pathlib import Path
import io,json,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'qwen'))
import document,verified
sys.path.insert(0,str(verified.Q))
import branch,run
class Codec:
    def chat(self,text):return [1]+list(text.encode())+[2]
    def decode(self,row):return ''.join(chr(x) for x in row)
class Model:
    budget=2048
    def __init__(self):self.resets=0
    def reset(self):self.resets+=1
class Document(unittest.TestCase):
    def setUp(self):
        self.codec=Codec()
        self.model=Model()
        self.raw=b'{"document":"sample","questions":["a","b","c"]}'
        self.request=document.parse(self.raw,self.codec,6)
    def test_bad(self):
        for item in [b'[]',b'{}',b'{"document":"a","questions":["x"]}',
                    b'{"document":"a","document":"b","questions":["x","y"]}',
                    b'{"document":"a","questions":["x","y"],"tools":[]}',
                    b'{"document":"a","questions":["x","  "]}',
                    b'{"document":"a","questions":[true,null]}',b'[[',b'\xff',
                    self.raw.replace(b'sample',b'c'*2048)]:
            with self.assertRaises(ValueError):document.parse(item,self.codec,12)
    def test_change(self):
        self.request[0][1][1]=10
        with self.assertRaises(ValueError):document.evaluate(self.model,self.codec,self.request,6)
    def test_checked(self):
        def generate(model,rows,count,**kwargs):
            return [[rows[0][-2]]],dict(stopped=True)
        with patch.object(branch.Prefix,'capture',return_value=object()) as capture, \
             patch.object(run,'decode',side_effect=generate) as decode:
            rows=document.evaluate(self.model,self.codec,self.request,6,True)
            self.assertEqual([r['answer'] for r in rows],['a','b','c'])
            self.assertTrue(all(r['shared_tokens'] and r['compared'] and not r['mismatch'] for r in rows))
            self.assertEqual(capture.call_count,1)
            self.assertEqual(decode.call_count,6)
            self.assertEqual(self.model.resets,3)
    def test_independent_default(self):
        with patch.object(branch.Prefix,'capture',side_effect=AssertionError('captured a prefix')), \
             patch.object(run,'decode',return_value=([[99]],dict(stopped=True))) as decode:
            rows=document.evaluate(self.model,self.codec,self.request,6)
            self.assertTrue(all(not r['shared_tokens'] and not r['compared'] and not r['mismatch'] for r in rows))
            self.assertEqual(decode.call_count,3)
            self.assertTrue(all('saved' not in c.kwargs for c in decode.call_args_list))
    def test_reuse_is_explicit(self):
        with patch.object(branch.Prefix,'capture',return_value=object()) as capture, \
             patch.object(run,'decode',return_value=([[100]],dict(stopped=True))) as decode:
            rows=document.evaluate(self.model,self.codec,self.request,6,reuse=True)
            self.assertTrue(all(r['shared_tokens'] and not r['compared'] and not r['mismatch'] for r in rows))
            self.assertEqual(capture.call_count,1)
            self.assertTrue(all('saved' in c.kwargs for c in decode.call_args_list))
    def test_unequal(self):
        self.request[0][0].append(3)
        with patch.object(branch.Prefix,'capture',side_effect=AssertionError('captured a prefix')), \
             patch.object(run,'decode',return_value=([[99]],dict(stopped=True))):
            rows=document.evaluate(self.model,self.codec,self.request,6,grouped=True)
            self.assertTrue(all(r['lanes']==1 and r['shared_tokens']==0 for r in rows))
    def test_wrong_tokens_or_stop_fall_back(self):
        for stale in [([122],True),([97]*6,False)]:
            def generate(model,rows,count,**kwargs):
                a,flag=stale if 'saved' in kwargs else ([97]*6,True)
                return [a],dict(stopped=flag)
            with patch.object(branch.Prefix,'capture',return_value=object()), \
                 patch.object(run,'decode',side_effect=generate):
                rows=document.evaluate(self.model,self.codec,self.request,6,True)
                self.assertTrue(all(r['answer']=='aaaaaa' and r['stopped'] and
                                     r['mismatch'] and not r['shared_tokens'] for r in rows))
    def test_cancel(self):
        with patch.object(branch.Prefix,'capture',return_value=object()), \
             patch.object(run,'decode',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):document.evaluate(self.model,self.codec,self.request,6)
            self.assertEqual(self.model.resets,2)
if __name__=='__main__':unittest.main()
