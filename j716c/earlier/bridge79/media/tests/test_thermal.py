"""No device access. Exercise the lab monitor with tiny disposable files."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from live import guard, run


class Monitor(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.system_owner = guard._system_owner
        self.enterContext(patch.object(guard, '_system_owner', return_value=os.getuid()))
        self.enterContext(patch.object(guard, 'HWMON', root))
        self.enterContext(patch.object(guard.time, 'time', return_value=1000))
        self.sensor = root/'hwmon99'/'temp13_input'
        self.sensor.parent.mkdir()
        self.sensor.write_text('48550\n')
        self.name = self.sensor.parent/'name'
        self.name.write_text('macsmc_hwmon\n')
        self.label = self.sensor.parent/'temp13_label'
        self.label.write_text('TCMb\n')
        self.ac = root/'ac'
        self.ac.write_text('1\n')
        self.path = root/'thermal.json'
        self.thermal = guard.Thermal(self.path, self.ac)
        self.write()

    def write(self, **kw):
        doc = dict(t=999.7, events={'up':2}, die_c=44.5, sensor=str(self.sensor))
        doc.update(kw)
        self.path.write_text(json.dumps(doc))

    def test_select_hotter_and_renumber(self):
        self.assertEqual(self.thermal.sample(), 48.55)
        self.write(die_c=55)
        self.assertEqual(self.thermal.sample(), 55)
        self.assertEqual((self.thermal.peak, self.thermal.samples), (55, 2))

    def test_faults(self):
        for kw in [{'events':{k:1}} for k in ('down','hard','sensor-lost')] + [
                {'t':997}, {'t':1000.4}, {'t':float('inf')}, {'events':None},
                {'events':[]}, {'events':{'hard':False}}, {'events':{'up':-1}},
                {'die_c':70}, {'die_c':True}, {'die_c':0}, {'die_c':float('nan')},
                {'die_c':'45'}, {'sensor':str(self.ac)}, {'sensor':'../temp7_input'}]:
            with self.subTest(change=kw),self.assertRaises(guard.GuardError):
                self.write(**kw)
                self.thermal.sample()
        self.assertEqual(self.thermal.samples,0)

    def test_fail_before_arbitrary_path_access(self):
        self.write(sensor=str(self.sensor.parent.parent/'sensitive'))
        with patch.object(guard, '_state', wraps=guard._state) as read:
            with self.assertRaises(guard.GuardError):
                self.thermal.sample()
            read.assert_called_once_with(self.path, report=True)

    def test_missing_repeated_or_oversized(self):
        good=self.path.read_text()
        for bad in ('', '[]', '{}', 'x'*8193, good[:-1]+',"t":1000}'):
            self.path.write_text(bad)
            with self.assertRaises(guard.GuardError):
                self.thermal.sample()
        self.write()
        for path, value in ((self.name,'other'),(self.label,'TCMa'),(self.sensor,'70000'),
                            (self.sensor,'0'),(self.sensor,'5'*150),(self.ac,'0')):
            previous=path.read_text()
            path.write_text(value)
            with self.subTest(path=path), self.assertRaises(guard.GuardError):
                self.thermal.sample()
            path.write_text(previous)

    def test_invalid_metadata(self):
        self.path.chmod(0o666)
        with self.assertRaises(guard.GuardError):
            self.thermal.sample()
        self.path.chmod(0o600)
        with patch.object(guard,'_system_owner',return_value=os.getuid()+1), self.assertRaises(guard.GuardError):
            self.thermal.sample()
        other=self.path.with_suffix('.other')
        self.path.rename(other)
        self.path.symlink_to(other)
        with self.assertRaises(guard.GuardError):
            self.thermal.sample()
        self.path.unlink()
        os.mkfifo(self.path)
        with self.assertRaises(guard.GuardError):
            self.thermal.sample()
        with self.assertRaises(guard.GuardError),guard.lease(self.path):
            self.fail('accepted a named pipe')

    def test_host_and_namespace_owner(self):
        for owner in (0,65534,os.getuid(),12):
            with patch.object(os, 'stat') as st:
                st.return_value.st_uid = owner
                if owner in (0,65534) and owner != os.getuid():
                    self.assertEqual(self.system_owner(),owner)
                else:
                    with self.assertRaises(guard.GuardError):
                        self.system_owner()

    def test_plan_checks_temperature_before_admission(self):
        for value,expected in ((50,True),(60,False),(80,False),(0,False)):
            self.write(die_c=value)
            with patch.object(guard,'Thermal',return_value=self.thermal), \
                    patch.object(run,'preconditions',return_value=([], [], {'nodes':{}})):
                self.assertIs(run.plan('audio-graph')['ready'],expected)

    def test_idle_refuses_timeout_busy_unclosed_or_error(self):
        for status, trace, clear in ((1,b'',True), (0,b'',False), (1,b'x',False),
                                      (1,None,False),(2,b'',False),(None,b'',False)):
            with patch.object(guard.sp,'Popen') as spawn,patch.object(guard.os,'set_blocking'):
                proc=spawn.return_value.__enter__.return_value
                proc.wait.return_value=status
                proc.poll.return_value=status
                proc.stderr.read.return_value=trace
                if status is None:
                    proc.wait.side_effect=guard.sp.TimeoutExpired('fake',3)
                self.assertIs(guard.idle('/never-opened'),clear)
                if status == 1:proc.stderr.read.assert_called_once_with(1)
                if status is None:proc.kill.assert_called_once()


if __name__=='__main__':
    unittest.main()
