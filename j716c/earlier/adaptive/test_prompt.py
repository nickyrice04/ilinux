"""Exercise the TTY handshake without invoking the GPU."""
import os,socket,sys,threading,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
D=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(D/'qwen'),str(D/'overnight/tests')]
import test_resources,qwen,worker,service
import json

class WaitGuards(test_resources.Guard):
    def job(self,mhz=2652,third=2580):
        self.write('/run/eyelinux-cpu/status',json.dumps(dict(state='work',profile='H')))
        self.state.update(requested_khz=mhz*1000,cap_khz=mhz*1000)
        self.write(self.thermal,json.dumps(self.state))
        for i in (0,6,12):self.write(self.freq.format(i),str((mhz if i!=12 else third)*1000))
    def test_waiting_while_busy(self):
        for limit,other in [(2304,2292),(2652,2580),(2964,2880)]:
            self.job(limit,other)
            self.assertEqual(qwen.resources('gpu',waiting=True),55)
            self.rejected()
            with self.assertRaises(ValueError):qwen.resources('gpu',True,waiting=True)
    def test_waiting_still_bounded(self):
        self.job(3240,3180)
        with self.assertRaises(ValueError):qwen.resources('gpu',waiting=True)
        self.job()
        self.write(self.ac,'0')
        with self.assertRaises(ValueError):qwen.resources('gpu',waiting=True)
    def test_waiting_keeps_thermal_guard(self):
        self.job()
        self.state['die_c']=85
        self.write(self.thermal,json.dumps(self.state))
        with self.assertRaises(ValueError):qwen.resources('gpu',waiting=True)
    def burst(self,mhz=4044,last=3984):
        self.job(min(mhz,4380),last)
        k=mhz*1000
        self.state.update(requested_khz=k,cap_khz=k)
        self.write(self.thermal,json.dumps(self.state))
        self.write('/run/eyelinux-cpu/status',json.dumps(dict(profile='H',state='work',request_khz=k)))
        path='/run/ilinux-cpu/request'
        self.write(path,str(k)+'\n')
        owner={'from':[k,self.file(path).stat().st_mtime_ns],'pending':None}
        self.write('/run/eyelinux-cpu/owned',json.dumps(owner))
        self.write('/run/eyelinux-cpu/light-ok',json.dumps([k,201.8,200.]))
    def test_light_only_while_waiting(self):
        with patch.object(service.time,'clock_gettime',return_value=202):
            for m,n in ((3240,3180),(3696,3648),(4044,3984),(4308,4308),(4608,4608)):
                self.burst(m,n)
                self.assertEqual(qwen.resources('gpu',waiting=True),55)
                self.rejected()
                self.rejected(True)
                with self.assertRaises(ValueError):qwen.resources('gpu',True,waiting=True)
                with self.assertRaises(ValueError):qwen.resources('gpu',waiting=1)
    def test_light_steps(self):
        self.burst()
        self.state['cap_khz']=3432000
        self.write(self.thermal,json.dumps(self.state))
        for i in (0,6,12):self.write(self.freq.format(i),str(3240000 if i!=12 else 3432000))
        with patch.object(service.time,'clock_gettime',return_value=202):
            self.assertEqual(qwen.resources('gpu',waiting=True),55)
    def test_light_receipt(self):
        with patch.object(service.time,'clock_gettime',return_value=202),patch.object(service.time,'sleep'):
            for data in [[4044000,201,200],[4044000,202.05,200],[4044000,201.9,191],
                         [4044000,201.8,201.9],[4308000,201.8,200]]:
                self.burst()
                self.write('/run/eyelinux-cpu/light-ok',json.dumps(data))
                with self.assertRaises(ValueError):qwen.resources('gpu',waiting=True)
    def test_other_owner(self):
        self.burst()
        self.write('/run/eyelinux-cpu/owned',json.dumps({'from':[4044000,10],'pending':None}))
        with patch.object(service.time,'clock_gettime',return_value=202),patch.object(service.time,'sleep'):
            with self.assertRaises(ValueError):qwen.resources('gpu',waiting=True)
    def test_transition_read_twice(self):
        self.burst()
        self.write('/run/eyelinux-cpu/owned',json.dumps({'from':[4044000,10],'pending':None}))
        with patch.object(service.time,'sleep',side_effect=lambda _:self.job())as wait:
            self.assertEqual(qwen.resources('gpu',waiting=True),55)
            wait.assert_called_once_with(.13)
    def test_ac_removed_on_retry(self):
        self.job(3240,3180)
        with patch.object(service.time,'sleep',side_effect=lambda _:self.write(self.ac,'0')):
            with self.assertRaisesRegex(ValueError,'AC required'):qwen.resources('gpu',waiting=True)
class Prompt(unittest.TestCase):
    def pair(self):
        pair=socket.socketpair()
        for sk in pair:
            sk.settimeout(3)
            self.addCleanup(sk.close)
        return pair
    def test_sequence(self):
        parent,child=self.pair()
        proc=Mock(returncode=0)
        proc.poll.return_value=None
        closed=[]
        def hold():
            token=Mock()
            token.close.side_effect=lambda:closed.append(token)
            return token
        lease=SimpleNamespace(pause=hold())
        errors=[]
        def run():
            try:
                for _ in range(4):
                    worker.signal_state(child.fileno(),b'W')
                    self.assertIsNone(lease.pause)
                    worker.signal_state(child.fileno(),b'R')
                    self.assertIsNotNone(lease.pause)
            except BaseException as ex:errors.append(ex)
            finally:child.close()
        def check(mode,waiting=False):
            self.assertEqual(lease.pause is None,waiting)
        child.settimeout(None)
        with patch.object(qwen,'resources',check),patch.object(qwen,'inhibit',hold):
            th=threading.Thread(target=run,daemon=True)
            th.start()
            qwen.supervise(proc,parent,lease,'gpu')
            th.join(timeout=3)
            self.assertFalse(th.is_alive())
        self.assertFalse(errors,errors)
        self.assertEqual(len(closed),4)
    def test_malformed(self):
        parent,child=self.pair()
        child.sendall(b'R')
        p=Mock()
        p.poll.return_value=None
        with patch.object(qwen,'resources'),self.assertRaisesRegex(RuntimeError,'invalid worker'):
            qwen.supervise(p,parent,SimpleNamespace(pause=Mock()),'gpu')
    def test_lost_ack(self):
        parent,child=self.pair()
        child.setblocking(True)
        parent.sendall(b'N')
        with self.assertRaisesRegex(ValueError,'supervisor unavailable'):
            worker.signal_state(child.fileno(),b'R')
if __name__=='__main__':unittest.main()
