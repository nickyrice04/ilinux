"""Exercise the model guard against a private mock sysfs. Never change power state."""
from pathlib import Path
import json,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'qwen'))
import service

class Guard(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        root=Path(d.name)
        self.file=lambda p: root/p.lstrip('/')
        self.thermal='/run/ilinux-cpu/thermal.json'
        self.ac='/sys/class/power_supply/macsmc-ac/online'
        self.gpu='/sys/class/drm/renderD128/device/gpu_memory'
        self.freq='/sys/devices/system/cpu/cpufreq/policy{}/scaling_max_freq'
        self.state=dict(t=200.0,die_c=55,fan_assist={'status':'idle'},fans_rpm=[0,0],
                        events={},cap_khz=1992000,requested_khz=2100000)
        self.write(self.thermal,json.dumps(self.state))
        self.write(self.ac,'1')
        self.write('/proc/meminfo','MemAvailable: 100000000 kB')
        self.write(self.gpu,f'held_limit {50<<30}\nuser_committed {3<<30}')
        for i,val in [(0,1992000),(6,1992000),(12,1980000)]:self.write(self.freq.format(i),str(val))
        self.enterContext(patch.object(service,'Path',self.file))
        self.enterContext(patch.object(service.time,'time',return_value=200.5))
        self.assertEqual(service.resources('gpu',True),55)
    def write(self,path,value):
        p=self.file(path)
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(value)
    def rejected(self,start=False):
        with self.assertRaises(ValueError):service.resources('gpu',start)
    def test_on_battery(self):
        self.write(self.ac,'0')
        self.rejected()
    def test_clock(self):
        for i,normal in [(0,1992000),(6,1992000),(12,1980000)]:
            self.write(self.freq.format(i),'2500000')
            self.rejected()
            self.write(self.freq.format(i),str(normal))
    def test_sensors(self):
        for k,v in [('die_c',85),('die_c',-1),('t',196.49),('t',204),('cap_khz',2500000),
                    ('requested_khz',3000000),('fan_assist',{'status':'error'}),('fans_rpm',[0]),
                    ('fans_rpm',[0,-1]),('events',{'sensor-lost':1}),('events',{'down':1}),
                    ('events',{'hard':1})]:
            with self.subTest(k=k,v=v):
                self.write(self.thermal,json.dumps({**self.state,k:v}))
                self.rejected()
    def test_start_temperature(self):
        self.write(self.thermal,json.dumps({**self.state,'die_c':65}))
        self.rejected(True)
        self.assertEqual(service.resources('gpu'),65)
    def test_pressure(self):
        for mb in (60000,14000):
            self.write('/proc/meminfo',f'MemAvailable: {mb*1024} kB')
            self.rejected(True)
            if mb>16384:self.assertEqual(service.resources('gpu'),55)
            else:self.rejected()
    def test_gpu(self):
        self.write(self.gpu,f'held_limit {50<<30}\nuser_committed {5<<30}')
        self.rejected(True)
        self.assertEqual(service.resources('gpu'),55)
        self.write(self.gpu,f'held_limit {50<<30}\nuser_committed {47<<30}')
        self.rejected()
    def test_missing(self):
        self.file(self.thermal).unlink()
        with self.assertRaises(FileNotFoundError):service.resources('gpu')
if __name__=='__main__':unittest.main()
