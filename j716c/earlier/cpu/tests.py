"""No sudo, no real power changes. Simulate both supervisor and client state transitions."""
import hashlib,json,os,sys,signal,time,tempfile,select,unittest
from pathlib import Path
from unittest.mock import patch,Mock
import subprocess as sp
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import lab,compare as c,ceiling as g
FAKE="""
# Run the normal controller loops against a private state file with no device access.
from pathlib import Path
state_path=Path(sys.argv.pop())
def dry_command(mode):
    if mode!='safe' and mode not in PLAN: raise ValueError('bad mode')
    state_path.write_text(mode)
    return subprocess.Popen(['/usr/bin/true'],start_new_session=True)
def dry_mode():
    return state_path.read_text() or 'safe'
command=dry_command
service=lambda:None
original=lambda:dry_mode()=='safe'
baseline=lambda:require(original(),'baseline')
limits=lambda:PLAN.get(dry_mode(),BASE)
requested=lambda:2100000 if dry_mode()=='safe' else int(dry_mode())*1000
sample=lambda:dict(die_c=49,requested_khz=requested())
MODE=sys.argv[1]
FAST=PLAN[MODE]
print('ready',flush=True)
require(os.read(0,1)==b'B','start')
reason=burst(CLOCK()+12)
require(original(),'restore')
print('stock',reason,flush=True)
"""
def simulation(folder,mode,duration=12):
    assert duration in (12,24)
    data=c.payload().split('def main():')[0]+FAKE.replace('CLOCK()+12','CLOCK()+'+str(duration))
    path=Path(folder)/'state'
    path.write_text('safe')
    proc=sp.Popen([sys.executable,'-I','-B','-S','-c',data,mode,str(path)],
                  stdin=sp.PIPE,stdout=sp.PIPE,bufsize=0)
    return proc,path
class Test(unittest.TestCase):
    def simulated(self,mode,stop):
        with tempfile.TemporaryDirectory()as d:
            p,state=simulation(d,mode)
            try:
                c.wait_word(p,b'ready')
                p.stdin.write(b'B')
                c.wait_word(p,b'fast')
                self.assertEqual(state.read_text(),mode)
                if stop=='kill':p.kill()
                elif stop=='close':p.stdin.close()
                else:p.stdin.write(b'S')
                p.wait(timeout=5)
                # The forked safety process inherits the pipe. Keep its mock state
                # directory alive until the rollback command has also been reaped.
                if stop=='kill':
                    self.assertTrue(select.select([p.stdout],[],[],5)[0])
                    self.assertEqual(p.stdout.read(),b'')
                limit=time.monotonic()+4
                while time.monotonic()<limit and state.read_text()!='safe':time.sleep(.05)
                self.assertEqual(state.read_text(),'safe')
                if stop=='normal':
                    self.assertEqual(p.returncode,0)
                    self.assertEqual(p.stdout.readline().strip(),b'stock idle')
            finally:
                if p.poll() is None:p.kill()
                p.wait(timeout=3)
                p.stdin.close();p.stdout.close()
    def test_all_steps(self):
        for mode in g.PLAN:self.simulated(mode,'normal')
    def test_client_lost(self):self.simulated('3000','close')
    def test_supervisor_lost(self):self.simulated('3500','kill')
    def test_live_client(self):
        for warm in (True,False):
            with tempfile.TemporaryDirectory() as d:
                p,path=simulation(d,'3000')
                def fresh():
                    return path.read_text() or 'safe'
                class Client:
                    tick=check=None
                    def rest(self,dt,done,timeout):
                        start=time.monotonic()
                        while time.monotonic()-start<timeout:
                            self.tick()
                            mode=fresh()
                            x=dict(request=2100000 if mode=='safe' else int(mode)*1000,
                                    maximum=g.PLAN.get(mode,g.BASE))
                            if done(x):return
                            time.sleep(.01)
                        raise RuntimeError('timeout')
                client=Client()
                with patch.object(c,'authorize',return_value=p),patch.object(lab.thermal,'original',side_effect=lambda:fresh()=='safe'):
                    with c.temporary(client,'3000',prewarm=warm) as (pulse,_):
                        if not warm:
                            self.assertIsNone(pulse.fast_at)
                            client.rest(0,lambda x:pulse.status=='live' and c.ready(x,'3000'),3)
                        self.assertEqual(pulse.status,'live')
                        self.assertEqual(fresh(),'3000')
                        pulse.stop()
                    self.assertTrue(pulse.finished)
                    self.assertGreater(pulse.restored_at,pulse.fast_at)
                    self.assertEqual(fresh(),'safe')
    def test_known_encode(self):
        import encode
        self.assertEqual(encode.ORDER,encode.ORDER[::-1])
        self.assertEqual(len(set(encode.ORDER)),5)
        self.assertTrue(set(encode.ORDER)-{'2100'}<=set(g.PLAN))
        self.assertTrue(all(encode.ORDER.count(k)==2 for k in set(encode.ORDER)))
        encode.validate_encode(encode.FF,encode.KNOWN)
        with self.assertRaises(RuntimeError):encode.validate_encode(encode.FF,encode.KNOWN[:-1])
    def test_power(self):
        mock=Mock();mock.read_text.return_value='0'
        with patch.object(g,'AC',mock),self.assertRaisesRegex(RuntimeError,'AC lost'):g.sample()
    def test_telemetry(self):
        for key,v in [('die_c',85),('die_c',-1),('fans_rpm',[0]),('fans_rpm',[0,-1]),
                      ('events',{'hard':1}),('events',{'down':1}),('events',{'sensor-lost':1}),('t',95)]:
            t=dict(t=99,die_c=58,events={},fans_rpm=[0,0],fan_assist=dict(status='idle'))
            t[key]=v
            with self.assertRaises(RuntimeError):g.healthy(t,100)
    def test_bounds(self):
        for mode in ('full','4608','0','safeX','3500 --force'):
            with self.assertRaises(RuntimeError):g.command(mode)
    def test_stale_meter(self):
        rows=[dict(t=x,W=10+x,C=42)for x in (0,1,2)]
        with self.assertRaises(RuntimeError):lab.window(rows,0,2)
    def test_joules(self):
        rows=[dict(t=x*.25,W=10+x*.25,C=42)for x in range(9)]
        self.assertAlmostEqual(lab.window(rows,.25,1.75)['J'],16.5)
        self.assertAlmostEqual(lab.window(rows,.1,1.9)['J'],19.8)
    def test_limits(self):
        for mode,end in g.PLAN.items():
            data=dict(maximum=list(end),request=int(mode)*1000)
            self.assertTrue(c.ready(data,mode));c.check_step(data,mode,True)
            data['maximum'][2]+=1
            with self.assertRaises(RuntimeError):c.check_step(data,mode,False)
    def test_plan(self):
        self.assertEqual([k for k,v in c.cases() if k!='2100'],['2652','3000','3500','3500','3000','2652'])
    def test_rollback_when_power_lost(self):
        ops=[]
        with patch.multiple(g,MODE='3000',command=lambda m:ops.append(m),sample=Mock(side_effect=[
            dict(die_c=52),RuntimeError('power')]),stop_process=lambda p:None,restore=lambda:ops.append('reset')):
            r,w=os.pipe()
            try:
                os.write(w,b'.')
                with self.assertRaises(RuntimeError):g.backup(r,time.monotonic()+8)
            finally:os.close(r);os.close(w)
            self.assertEqual(ops,['3000','reset'])
if __name__=='__main__':unittest.main()
