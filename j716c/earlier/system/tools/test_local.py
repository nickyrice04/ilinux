import json
from pathlib import Path
import struct
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import local
import policy

def msg(i,payload):
    return {'jsonrpc':'2.0','id':i,'result':payload}
def data(*rows):
    return b'\n'.join(json.dumps(r).encode('utf8') for r in rows)
HELLO=msg(1,{'serverInfo':{'name':'craft-anything','version':'0.7.0'}})
def info(i,**kwargs):
    return msg(i,{'isError':False,'structuredContent':{'result':kwargs}})
SEQ = [HELLO,info(2,sha256='pin'), info(3,n=1)]
class Transport(unittest.TestCase):
    def test_reordering(self):
        self.assertEqual(local.decode(data(*SEQ[::-1]),1,'pin'),[{'n':1}])
    def test_missing_or_extra(self):
        for rows in (SEQ[1:], SEQ[:2], SEQ+SEQ[1:], SEQ+[info(4,n=0)]):
            with self.assertRaises(ValueError):local.decode(data(*rows),1,'pin')
    def test_drift(self):
        with self.assertRaises(ValueError):local.decode(data(*SEQ),1,'other')
        with self.assertRaises(ValueError):local.verify('/home/other')
    def test_errors(self):
        for failure in ({'id':3,'error':{'code':1}}, msg(3,{'isError':True})):
            with self.assertRaises(ValueError):
                local.decode(data(*SEQ[:2],failure),1,'pin')
    def test_bound(self):
        with self.assertRaises(ValueError):local.decode(b' '*local.LIMIT,1,'pin')
        with self.assertRaises(ValueError):local.encode([('arbitrary',{})])
    def test_session(self):
        r=[json.loads(line) for line in local.encode([('native_functions_list',{})]).splitlines()]
        self.assertEqual([x['params']['name'] for x in r[2:]],['core_target_open','native_functions_list'])
        self.assertEqual(r[2]['params']['arguments'],dict(path='/input'))
        a=local.make_argv(Path('/input'))
        for flag in ['--restricted','--unshare-all','--clearenv','--die-with-parent']:
            self.assertIn(flag,a)
        self.assertNotIn('--share-net',a)
        self.assertNotIn('--bind',a)
class Direct(unittest.TestCase):
    def test_bl(self):
        self.assertEqual(policy.direct_count(struct.pack('<II',0x94000002,0x94000001),16,24),2)
        self.assertEqual(policy.direct_count(struct.pack('<I',0x97ffffff),16,12),1)
        self.assertEqual(policy.direct_count(struct.pack('<I',0x14000002),16,24),0)
    def test_bounds(self):
        d=bytearray(128)
        d[:8]=bytes.fromhex('cffaedfe0c000001')
        struct.pack_into('<II',d,16,1,72)
        struct.pack_into('<II16sQQQQ',d,32,25,72,b'__TEXT_EXEC',1024,32,104,24)
        self.assertEqual(policy.body(d,1044,4),bytes(4))
        for entry,size in [(1023,4),(1044,8),(1032,-1)]:
            with self.assertRaises(ValueError):policy.body(d,entry,size)
if __name__=='__main__':unittest.main()
