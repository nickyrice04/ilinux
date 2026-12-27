"""Offline: mocked controller and paths, no real clock or power policy writes."""
import json,os,runpy,signal,subprocess,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch,Mock
here=Path(__file__).resolve().parent
m=runpy.run_path(str(here/'eyelinux-auto'))
g=m['guard_env']
t={'fan_assist':{'status':'idle'},'fans_rpm':[0,0],'t':99,'die_c':57,'events':{}}
class Tests(unittest.TestCase):
    def test_trigger(self):
        z=m['Trigger']()
        self.assertEqual(b''.join(z.update(x,'stock') for x in (3,1,4,3)),b'...B')
        self.assertEqual(b''.join(z.update(x,'fast') for x in (.4,1,1,1.5,0,0,0,0)),b'.......S')
        self.assertEqual(z.update(19,'restoring'),b'.')
    def test_bad_telemetry(self):
        g['healthy'](t,100)
        for override in [{'t':97},{'die_c':85},{'events':{'hard':1}},{'events':{'down':1}},
                         {'events':{'sensor-lost':1}},{'fans_rpm':[]},{'fan_assist':{'status':'failed'}}]:
            with self.assertRaises(RuntimeError):g['healthy'](dict(t,**override),100)
        with patch.dict(g,AC=Mock(read_text=lambda:'0')):
            with self.assertRaises(RuntimeError):g['sample']()
    def test_disconnect(self):
        for reason in ['eof','ac','timeout']:
            with self.subTest(reason=reason):
                events=[]
                def command(arg):
                    events.append(arg)
                    return Mock(returncode=0,poll=lambda:0)
                with patch.dict(g,command=command,original=lambda:True,
                         CLOCK=Mock(side_effect=[0,0,0,4 if reason=='timeout' else 1]),
                         sample=Mock(side_effect=[t,RuntimeError('unplugged') if reason=='ac' else t]),
                         stop_process=lambda p:events.append('stopped' if p else 'no')):
                    rd,wr=os.pipe()
                    os.write(wr,b'.')
                    os.close(wr)
                    try:
                        if reason in ('ac','timeout'):
                            with self.assertRaises(RuntimeError):g['backup'](rd,30)
                        else:g['backup'](rd,30)
                        self.assertEqual(events,['3000','stopped','safe','stopped'])
                    finally:os.close(rd)
    def test_late_controller(self):
        with tempfile.TemporaryDirectory() as folder:
            state=Path(folder)/'mock'
            def command(mode):
                code='from pathlib import Path; import time;time.sleep('+('0.15' if mode=='3000' else '0')+');Path('+repr(str(state))+').write_text('+repr(mode)+')'
                return subprocess.Popen([sys.executable,'-I','-c',code],start_new_session=True)
            with patch.dict(g,command=command,sample=lambda:t,original=lambda:state.read_text()=='safe'):
                rd,wr=os.pipe()
                os.write(wr,b'.');os.close(wr)
                try:g['backup'](rd,time.monotonic()+30)
                finally:os.close(rd)
                time.sleep(.25)
                self.assertEqual(state.read_text(),'safe')
    def test_session_deadline(self):
        # No actual session or controller is started.
        from contextlib import contextmanager
        client=Mock()
        @contextmanager
        def mockguard(seconds,log):
            self.assertEqual(seconds,17)
            yield client
        seconds=[0]
        def advance(dt):seconds[0]+=dt
        with patch.dict(m['session'].__globals__,managed=mockguard,clock=lambda:seconds[0],
                        time=Mock(sleep=advance)),patch('builtins.print'):
            m['session'](15,print)
        self.assertEqual([c.args[0] for c in client.tick.call_args_list],[True]*18+[False]*12)
    def test_stopped_client_on_timeout(self):
        calls=[]
        with patch.dict(g,baseline=lambda:None,start_backup=lambda end:(101,50),
                        CLOCK=Mock(side_effect=[0,4]),sample=lambda:t,original=lambda:True,
                        os=Mock(close=lambda fd:calls.append(fd),waitpid=lambda pid,n:(pid,0))):
            with self.assertRaisesRegex(RuntimeError,'client lost'):
                g['burst'](79)
        self.assertEqual(calls,[50])
    def test_invalid_request(self):
        with self.assertRaises(RuntimeError):g['command']('full')
    def test_heartbeat(self):
        # Run the controller protocol as this user. The fake controller
        # only toggles a file in a fresh test directory.
        with tempfile.TemporaryDirectory() as folder:
            fake="""\nmock=Path(sys.argv[2])
def command(m):
    mock.write_text(m)
    return subprocess.Popen(['/usr/bin/true'],start_new_session=True)
def sample():return {'die_c':50,'requested_khz':requested()}
def limits():return FAST if mock.read_text()=='3000' else BASE
def requested():return 3000000 if mock.read_text()=='3000' else 2100000
def original():return requested()==2100000
baseline=service=lambda:None
os.geteuid=lambda:0
main()
"""
            pth=Path(folder)/'state'
            for drop in (False,True):
                pth.write_text('safe')
                code=m['GUARD'].split("if __name__==")[0]+fake
                p=subprocess.Popen([sys.executable,'-I','-S','-B','-c',code,'20',str(pth)],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
                try:
                    self.assertEqual(p.stdout.readline().strip(),b'ready')
                    p.stdin.write(b'B');p.stdin.flush()
                    self.assertEqual(p.stdout.readline().strip(),b'fast')
                    if drop:p.kill()
                    else:
                        p.stdin.write(b'S');p.stdin.flush()
                        self.assertEqual(p.stdout.readline().strip(),b'stock idle')
                    p.stdin.close()
                    p.wait(timeout=4)
                    self.assertEqual(p.stdout.read(),b'')
                    self.assertEqual(pth.read_text(),'safe')
                finally:
                    if p.poll() is None:p.kill();p.wait()
                    p.stdout.close();p.stdin.close()
if __name__=='__main__':unittest.main()
