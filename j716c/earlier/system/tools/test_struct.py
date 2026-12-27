"""Negative controls. Only the local transport and generated branch shapes."""
import os,struct,sys,time,unittest,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import flush,ordered,structure,display
class Ordered(unittest.TestCase):
    def step(self,events,expected=1):
        rd,wr=os.pipe()
        try:
            os.write(wr,b''.join(json.dumps(v).encode()+b'\n' for v in events))
            os.close(wr)
            buf=bytearray()
            ordered.collect(rd,buf,expected,time.monotonic()+.1)
            return buf
        finally:os.close(rd)
    def test_message_then_reply(self):
        self.assertTrue(self.step([dict(method='notifications/progress'),dict(result={},id=1)]))
    def test_wrong_id(self):
        for i in [True,None,0,5]:
            with self.assertRaises(ValueError):self.step([dict(id=i,result={})])
    def test_refused(self):
        with self.assertRaises(ValueError):self.step([dict(id=1,result=dict(isError=True))])
    def test_unexpected(self):
        with self.assertRaises(ValueError):self.step([dict(method='do_stuff')])
    def test_pipelined(self):
        with self.assertRaises(ValueError):self.step([dict(id=1,result={}),dict(id=2,result={})])
    def test_eof(self):
        with self.assertRaises(ValueError):self.step([])
class Paths(unittest.TestCase):
    def test_branch(self):
        codes=[0x54000040,0xb4000040,0x36000040,0x14000002,0x17fffffe]
        rows=[('control','',c) for c in codes]+[('ret','',0)]
        self.assertEqual(flush.controls(rows),[[1,2],[2,3],[3,4],[5],[2],[]])
    def test_cycle(self):
        g=[[1,2],[0],[3],[]]
        self.assertTrue(flush.reaches(g,0,3))
        self.assertFalse(flush.reaches(g,0,3,[2]))
        self.assertFalse(flush.reaches(g,0,3,[0]))
    def test_bad_guard(self):
        with self.assertRaises(ValueError):flush.io([('ret','',0)]*662)
        with self.assertRaises(ValueError):flush.embedded([('ret','',0)]*15)
    def test_ambiguous_symbol(self):
        obj=dict(name='abc',name_source='export',size=4)
        self.assertTrue(structure.unique([obj],'ab')==obj)
        for arr in ([],[obj,obj],[dict(obj,name_source='synthetic')],[dict(obj,size=5500)]):
            with self.assertRaises(ValueError):structure.unique(arr,'ab')
    def test_mixed_call_evidence(self):
        f=struct.pack('<I',0x94000001)
        def count(placeholder='target',indirect=False):
            return structure.branch_calls(f,0,4,'target','target',placeholder,
                     [dict(name='target',indirect=indirect)])
        self.assertEqual(count(),1)
        with self.assertRaises(ValueError):count(indirect=True)
        with self.assertRaises(ValueError):count(placeholder='unknown')
    def test_slot_guard(self):
        # Only synthetic edge shapes and made-up register and stack values.
        rows=[('nop','',0)]*662
        rows[12]=('mov','mov x24, x2',0)
        rows[62]=('b','',0x14000019)
        rows[64]=('ret','',0)
        rows[87]=('stp','stp x29, x24, [sp, #16]',0)
        rows[353]=('b.ne','',0x54000000+10*32)
        rows[354]=rows[363]=('ldr','ldr x22, [sp, #24]',0)
        rows[355]=('b','',0x14000009)
        rows[527]=('cbnz','cbnz x22, L',0xb5000000+29*32)
        rows[543]=('bl','',0x94000000)
        self.assertTrue(flush.io(rows)['call_has_bypass'])
        for pos,alt in [(12,('mov','mov x20, x2',0)),(62,rows[0]),(353,rows[0]),
                        (354,('ldr','ldr x22, [sp, #16]',0)),
                        (363,('ldr','ldr x21, [sp, #24]',0)),
                        (527,('cbnz','cbnz x22, L',0xb5000000+27*32)),
                        (539,('ret','',0)),(556,('b','',0x17fffff3))]:
            bad=rows.copy()
            bad[pos]=alt
            with self.subTest(pos=pos),self.assertRaises(ValueError):flush.io(bad)
    def test_batched_loop(self):
        def check(rows):
            calls=[]
            ok=display.grouped(lambda k:rows,None,None,lambda *args:calls.append(args))
            self.assertEqual(calls,[('batch','single',1)])
            self.assertTrue(ok['frame_clock_unknown'])
            return ok['single_completion_call_inside_loop']
        ins=[('nop','',0),('bl','',0x94000020),('b.ne','',0x54ffffe0),('ret','',0)]
        self.assertTrue(check(ins))
        for pos,alt in [(0,ins[3]),(1,ins[0]),(2,ins[0]),(2,ins[1])]:
            bad=ins.copy()
            bad[pos]=alt
            with self.subTest(pos=pos),self.assertRaises(ValueError):check(bad)
if __name__=='__main__':unittest.main()
