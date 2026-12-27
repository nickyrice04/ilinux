"""Simulate clock requests and client loss. This file never calls the real CPU controller."""
import sys,unittest,os,tempfile,time
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parent))
import lab,tests,compare,balanced as b

class Test(unittest.TestCase):
    def test_eligibility(self):
        r=b.Rule()
        for i in range(50):self.assertFalse(r.start(5.9,55,i,100))
        self.assertFalse(r.start(17,55,50,100))
        self.assertFalse(r.start(18,63,51,100))
        self.assertFalse(r.start(7,60,52,100))
        self.assertTrue(r.start(6,60,53,100))
        self.assertFalse(r.start(8,60,96,100))
        self.assertFalse(r.start(18,60,97,100))
    def test_limits(self):
        r=b.Rule()
        self.assertFalse(r.stop(2.8,69,2,21))
        self.assertFalse(r.stop(2.8,69,2.25,21))
        self.assertFalse(r.stop(6.9,69,2.5,20))
        self.assertFalse(r.stop(0,69,3,19))
        self.assertFalse(r.stop(0,69,3.25,19))
        self.assertEqual(r.stop(0,69,3.5,19),'light work')
        self.assertEqual(r.stop(18,73,1,99),'warm')
        self.assertEqual(r.stop(18,65,16,99),'time limit')
        self.assertEqual(r.stop(18,55,1,0),'end')
    def test_cool(self):
        r=b.Rule();r.cooldown(2.)
        for i in range(23):self.assertFalse(r.start(15,52,i,100))
        self.assertFalse(r.start(18,55,23.,100))
        self.assertTrue(r.start(6,55,23.25,100))
    def test_load(self):
        self.assertAlmostEqual(b.busy((2,5),(2.5,5+6*b.HZ)),12.)
        for t,count in [(3.9,11),(2.25,2),(2,5)]:
            with self.assertRaises(RuntimeError):b.busy((2,4),(t,count))
    def test_no_sudo_without_session(self):
        with patch.object(b,'acquire',return_value=MockContext()),patch.object(b,'preflight'),patch.object(b,'privilege')as p:
            with patch.object(sys,'argv',['balanced','--check']):b.main()
            p.assert_not_called()
    def test_stock_check_on_cancel(self):
        with patch.object(b,'acquire',return_value=MockContext()),patch.object(b,'preflight'),patch.object(b,'privilege')as p,patch.object(b.guard,'original',return_value=True)as stock,patch.object(b.Live,'session',side_effect=KeyboardInterrupt)as live,patch.object(sys,'argv',['balanced','--session','600']),patch('builtins.print'):
            with self.assertRaises(KeyboardInterrupt):b.main()
            p.assert_called_once()
            live.assert_called_once_with(600)
            stock.assert_called_once()
    def test_restoration_failure_is_visible(self):
        with patch.object(b,'acquire',return_value=MockContext()),patch.object(b,'preflight'),patch.object(b,'privilege'),patch.object(b.guard,'original',return_value=False),patch.object(b.Live,'session'),patch.object(sys,'argv',['balanced','--session','20']),patch('builtins.print'):
            with self.assertRaisesRegex(RuntimeError,'sudo ilinux-cpu safe'):b.main()
    def test_failed_auth_never_starts(self):
        with patch.object(b,'acquire',return_value=MockContext()),patch.object(b,'preflight'),patch.object(b,'privilege',side_effect=RuntimeError('authorization failed')),patch.object(b.Live,'session')as live,patch.object(sys,'argv',['balanced','--session','20']):
            with self.assertRaisesRegex(RuntimeError,'authorization failed'):b.main()
            live.assert_not_called()
    def test_ends_on_panel_blank_and_hot_start_stays_at_stock(self):
        client=b.Live(lambda _:None)
        # Simulated CPU use. No controller may start with hot samples even
        # when multiple CPUs are saturated.
        with patch.object(b,'clock',return_value=0),patch.object(b.time,'sleep'),patch.object(b,'stamp',return_value=(0,0)),patch.object(b,'busy',return_value=18),patch.object(b,'display',side_effect=[240,240,240,0]),patch.object(client,'sample',return_value=dict(C=63)),patch.object(client,'interval')as start:
            client.session(60)
            start.assert_not_called()
    def test_cancel_before_activation(self):
        client=b.Live(lambda _:None)
        client.cancelled=lambda:True
        with patch.object(b,'temporary')as p,self.assertRaises(RuntimeError):
            try:client.sample()
            finally:p.assert_not_called()
    def test_reject_unsupported_modes(self):
        for value in ('full','3000','3500','2100','',2652):
            with self.assertRaises(RuntimeError):b.Live(print,value)
    def test_reject_bad_duration(self):
        with patch.object(b,'acquire',return_value=MockContext()),patch.object(b,'preflight'),patch.object(b,'privilege')as p:
            for arg in ['-1','0','1800']:
                with patch.object(sys,'argv',['balanced','--session',arg]),self.assertRaises(RuntimeError):b.main()
            p.assert_not_called()
    def exercise(self,why):
        with tempfile.TemporaryDirectory()as folder:
            p,path=tests.simulation(folder,b.MODE)
            current=lambda:path.read_text() or 'safe'
            def sample():
                mode=current()
                if why=='power' and mode!='safe':raise RuntimeError('AC lost')
                return dict(requested_khz=int(mode)*1000 if mode!='safe'else 2100000,die_c=75 if why=='warm' else 48)
            def caps():return b.guard.PLAN.get(current(),b.BASE)
            events=[]
            live=b.Live(events.append)
            try:
                with patch.object(compare,'authorize',return_value=p)as auth,patch.object(lab.thermal,'original',side_effect=lambda:current()=='safe'),patch.object(b.guard,'sample',side_effect=sample),patch.object(b.guard,'limits',side_effect=caps),patch.object(b,'display',return_value=0 if why=='panel off'else 240),patch.object(b,'busy',return_value=0 if why=='light work' else 18),patch.object(b,'POLL',.06):
                    if why=='power':
                        with self.assertRaises(RuntimeError):live.interval(time.monotonic()+10)
                    else:
                        label=live.interval(time.monotonic()+(0 if why=='end'else 10))
                        self.assertEqual(label,why)
                        # Ending while the clock request is in flight is valid. A
                        # quick stop must not wait for a higher ceiling to arrive.
                        self.assertIn(events,(['request','active','stock '+why],['request','stock '+why]))
                        self.assertGreater(live.rule.until,time.monotonic()+20)
                    auth.assert_called_once_with('2652')
                    self.assertEqual(current(),'safe')
                    self.assertIsNone(live.check)
                    self.assertIsNone(live.tick)
            finally:
                if p.poll() is None:p.kill()
                p.stdin.close();p.stdout.close();p.wait(timeout=4)
    def test_end(self):self.exercise('end')
    def test_power(self):self.exercise('power')
    def test_warm(self):self.exercise('warm')
    def test_light(self):self.exercise('light work')
    def test_panel(self):self.exercise('panel off')

class MockContext:
    def __enter__(self):return self
    def __exit__(self,*_):return False
if __name__=='__main__':unittest.main()
