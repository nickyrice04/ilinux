import sys
from pathlib import Path
import unittest
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import desktop as d

class Transition(unittest.TestCase):
    def setUp(self):
        self.state='A'
        self.calls=[]
        self.data=(1,2,'anonymous',[100,80])
        def switch(num):
            self.calls.append(num)
            self.state={1:'A',2:'B'}[num]
        for attr,m in [('switch',switch),('confirm',lambda _,s:s==self.state),
                       ('eligible',lambda:True),('read',lambda _:[]),('check_idle',lambda p:None)]:
            p=patch.object(d,attr,m)
            p.start()
            self.addCleanup(p.stop)
    def test_schedule(self):
        for k in d.ORDER:
            d.select_desktop(self.data,None,k)
        d.restore(self.data)
        self.assertEqual(self.state,'A')
        self.assertEqual(self.calls,[2,1,2,1,2,1])
    def test_activity_before_switch(self):
        with patch.object(d,'check_idle',side_effect=RuntimeError('in use')):
            with self.assertRaises(RuntimeError):d.select_desktop(self.data,None,'B')
        self.assertFalse(self.calls)
    def test_another_window_opened(self):
        with patch.object(d,'read',return_value=[dict(id=2)]):
            with self.assertRaises(RuntimeError):d.select_desktop(self.data,None,'B')
        self.assertFalse(self.calls)
    def test_restore_on_abort(self):
        self.state='B'
        d.restore(self.data)
        self.assertEqual(self.calls,[1])
    def test_never_override_new_workspace(self):
        self.state='another'
        with self.assertRaises(RuntimeError):d.restore(self.data)
        self.assertFalse(self.calls)
    def test_prompt_interrupt(self):
        with patch.object(d,'eligible',return_value=False):
            with self.assertRaises(RuntimeError):d.select_desktop(self.data,None,'B')
        self.assertFalse(self.calls)
if __name__=='__main__':unittest.main()
