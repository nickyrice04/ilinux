"""Test private request pacing using synthetic sensor readings. No device writes."""
from pathlib import Path
import unittest,sys
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'qwen'))
import service

class Pace(unittest.TestCase):
    def check(self,points):
        state={'clock':0}
        def wait(t):state['clock']+=t
        clock=Mock()
        clock.monotonic.side_effect=lambda:state['clock']
        clock.sleep.side_effect=wait
        with patch.object(service,'resources',side_effect=points),patch.object(service,'time',clock):
            return service.pace('gpu')
    def test_cool(self):
        self.assertEqual(self.check([72.9]),0)
    def test_early_rest(self):
        self.assertEqual(self.check([73,71,70,68]),.75)
    def test_warming(self):
        self.assertEqual(self.check([73,76,77,77,69,61]),1.5)
    def test_hot(self):
        self.assertEqual(self.check([78,78,75,70,64,60]),2)
    def test_long(self):
        self.assertGreater(self.check([74]*31+[60]),6)
    def test_stale(self):
        with self.assertRaises(ValueError):self.check([73,ValueError('stale')])
    def test_timeout(self):
        with self.assertRaisesRegex(ValueError,'cooldown'):self.check([78]*380)
if __name__=='__main__':unittest.main()
