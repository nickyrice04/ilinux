"""Replay build 58 data. Any constructed 79 sample below is strictly synthetic."""
import copy
from pathlib import Path
import os
import sys
import tempfile
import subprocess
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import check as c
import screening as s

SAMPLE={lane:s.decode((HERE/'work/baseline-input'/(lane+'.json')).read_bytes())
        for lane in s.LANES if lane!='io'}
IO_SAMPLE=s.decode((HERE/'io/evidence/probe-58-frozen.json').read_bytes())
SAMPLE['io']=s.io_public(IO_SAMPLE)
DEVICES=dict(schema='device-readiness/1',verdict='ready',camera=dict(ready=True),
             usb=dict(typec_ports=[{}]*4),onboard=dict(wifi=[{}],bluetooth=[{}],sound_cards=[{},{}]))
PAST=(HERE.parent/'logs/boot79-uffh_o_h/settled.txt').read_text().partition('saved ')[0]
SUITE='a'*64


def fixture(build='58',baseline=None,boot='a',after=None):
    parts=copy.deepcopy(SAMPLE)
    trial=build=='79'
    start=245 if trial else 2739
    parts['io']['kernel']['uptime_s']=start+1
    if trial:
        for lane in s.LANES:
            doc=parts[lane]
            kernel=doc['platform'] if lane=='media' else doc['kernel']
            kernel['build']=79 if lane=='inference' else '79'
            if lane!='inference':
                kernel['release']=s.release('79')
            if lane not in ('cpu','graphics'):
                kernel['uptime_s']=246
        parts['cpu']['uptime_s']=245.5
        io=parts['io']
        rows={row['id']:row for row in io['checks']}
        rows['kernel.identity']['value']=s.BUILDS['79']
        io['kernel']['io_modules_loaded'].append('xhci_hcd')
        rows['kernel.io_modules']['value']+=1
        io['usb']['xhci']['xhci_hcd']='module'
        rows['usb.xhci']['value']['xhci_hcd']='module'
        for flag in s.TRIAL_FLAGS:
            parts['cpu']['cmdline_flags'][flag]=True
        cpu={x['id']:x for x in parts['cpu']['checks']}
        cpu['kernel.identity']['value']['build_id']=s.BUILDS['79']
        cpu['services.requester'].update(expect='masked',value=['masked','inactive','dead','0'])
        cpu['services.thermal_program']['value']='/usr/local/lib/ilinux/thermald'
        parts['cpu']['checks'].extend([
            dict(id='hwmon.thermal_pressure',status='untested',value=0),
            dict(id='services.eyelinux-cpu79.service',status='pass',value=['not-found','inactive']),
            dict(id='kernel_thermal.cpu_throttle',status='pass',value={'cpufreq-0':0}),
        ])
        parts['cpu']['counts']['pass']+=2
        parts['cpu']['counts']['untested']=1
        parts['power']['kernel']['trial']=True
        parts['power']['context']['watchdog']['open_timeout']='900'
        g=parts['graphics']
        g.update(build='79',runtime=dict(status='untested'),hardware_tested=False)
        g['checks']=[row for row in g['checks'] if row['id']!='kernel.loaded_module_identity']
        parts['media']['snapshot']['speaker_safety']['selfcheck']['kernel']=s.release('79')
        m=parts['inference']
        m['checks']['boot']='guarded_trial'
        m['workloads']=dict.fromkeys(m['workloads'],'blocked_by_release')
    return dict(schema=c.VER,build=build,suite=SUITE,boot=boot*64,
                after_trial=c.token(after) if after else None,
                reference=s.digest(s.encoded(baseline)) if baseline else None,
                devices=s.fixed_devices(DEVICES),trial_rows=24 if trial else 0,
                lanes=parts,start=start,end=start+2)


class Suite(unittest.TestCase):
    def setUp(self):
        self.a=fixture()
        self.b=fixture('79',self.a,'b')
        self.r=fixture('58',self.a,'c',self.b)

    def test_both(self):
        for snap in (self.a,self.b,self.r):
            c.verify(snap,SUITE)
            self.assertFalse(c.summary(snap)['inference_authorized'])
        c.lineage([self.a,self.b,self.r])
        c.lineage([self.a,self.r])

    def test_earlier_boot(self):
        self.assertEqual(s.boot_check(PAST),24)
        for broken in [PAST.replace('OK','WARN',1),PAST.replace('PLANNED:','CHECK:'),
                       PAST.replace('watchdog auto-return armed','unrelated check'),PAST.split('OK',1)[1]]:
            with self.assertRaises(s.Stop):s.boot_check(broken)

    def test_io_exhaustive(self):
        for snap in [self.a,self.b]:
            clean=snap['lanes']['io']
            self.assertEqual(c.summary(snap)['io_pass'],27)
            for index in range(27):
                for status in ('fail','skip','warn','untested',None):
                    bad=copy.deepcopy(clean)
                    if status is None:
                        bad['checks'].pop(index)
                    else:
                        bad['checks'][index]['status']=status
                    with self.subTest(index=index,status=status),self.assertRaises(s.Stop):
                        s.validate_io(bad,snap['build'])

    def test_io_conflicting_clean_values(self):
        clean=self.b['lanes']['io']
        def checks(doc):
            return {x['id']:x for x in doc['checks']}
        for edit in [lambda d:d['kernel'].update(board_j716c=False),
                     lambda d:d['kernel']['io_modules_loaded'].remove('xhci_hcd'),
                     lambda d:d['kernel']['io_modules_loaded'].append('unknown'),
                     lambda d:d['usb']['xhci'].update(xhci_hcd='builtin'),
                     lambda d:checks(d)['fs.root'].update(value='ro'),
                     lambda d:checks(d)['kernel.identity'].update(value=s.BUILDS['58']),
                     lambda d:checks(d)['kernel.io_modules'].update(value=0),
                     lambda d:checks(d)['usb.xhci'].update(value={'xhci_hcd':'module'}),
                     lambda d:d['journal'].update(boot_banner=False),
                     lambda d:d['journal'].update(entries=0),
                     lambda d:d['journal'].update(state='timeout'),
                     lambda d:d['journal'].update(counts={'storage':2}),
                     lambda d:d['counts'].update(fail=False),
                     lambda d:d['counts'].update(skip=1)]:
            data=copy.deepcopy(clean)
            edit(data)
            with self.assertRaises(s.Stop):s.validate_io(data,'79')
        with self.assertRaises(s.Stop):
            s.lane_check('io',clean,'79',263,265)

    def test_io_minimal_record(self):
        doc=copy.deepcopy(IO_SAMPLE)
        doc['journal']['examples']={'sd':'private note'}
        doc['mounts']=['private label']
        doc['input']={'attached':'private peripheral'}
        doc['checks'][6]['note']='private'
        self.assertNotIn(b'private',s.encoded(s.io_public(doc)))
        saved=copy.deepcopy(self.a)
        saved['lanes']['io']['mount']='private'
        with self.assertRaises(s.Stop):c.verify(saved,SUITE)

    def test_bounded_subprocess(self):
        # No probe, service or device. Limits are deliberately tiny.
        for n in [15,16,17]:
            with subprocess.Popen([sys.executable,'-IB','-c',f'print("x"*{n},end="")'],
                                  stdout=subprocess.PIPE) as child:
                if n<=16:
                    self.assertEqual(c.capture(child,2,'control',16),b'x'*n)
                else:
                    with self.assertRaises(s.Stop):c.capture(child,2,'overflow',16)
        with tempfile.TemporaryDirectory(dir='/tmp') as td:
            task=Path(td)/'sample.py'
            task.write_text('import time; time.sleep(5)')
            with self.assertRaisesRegex(s.Stop,'timeout'):
                c.run(task,end=c.uptime()+2,label='never responds',timeout=0.16)
            task.write_text('print("x"*129)')
            with patch.object(c,'MAX',64),self.assertRaisesRegex(s.Stop,'overlong'):
                c.run(task,end=c.uptime()+2,label='small')

    def test_headers(self):
        for lane in s.LANES:
            doc=SAMPLE[lane]
            for row,code in [(dict(doc,schema=False),0),(dict(doc,exit=False),0),(doc,1),
                             (dict(doc,verdict='unavailable'),0),(dict(doc,schema='stale'),0),
                             (dict(doc,exit=1,verdict='regression'),1),
                             (dict(doc,exit=2,verdict='unavailable'),2)]:
                with self.subTest(lane=lane),self.assertRaises(s.Stop):
                    s.header(lane,row,code)

    def test_window(self):
        for t in (240, s.LAST_START):
            s.window('79',t,t+32)
        for t,stop in [(239,240),(s.LAST_START+.01,380),(240,281),
                       (245,244),(float('inf'),float('inf'))]:
            with self.assertRaises(s.Stop):s.window('79',t,stop)
        s.window('58',9000,9001)

    def test_trial_pressure(self):
        for invalid in (None,False,1,-1,'0'):
            data=copy.deepcopy(self.b['lanes']['cpu'])
            row=next(x for x in data['checks'] if x['id']=='hwmon.thermal_pressure')
            row['value']=invalid
            with self.assertRaises(s.Stop):s.validate_cpu(data,'79')
        for skip in ('hwmon.thermal_pressure','services.eyelinux-cpu79.service','kernel_thermal.cpu_throttle'):
            data=copy.deepcopy(self.b['lanes']['cpu'])
            row=next(x for x in data['checks'] if x['id']==skip)
            data['checks'].remove(row)
            data['counts'][row['status']]-=1
            with self.assertRaises(s.Stop):s.validate_cpu(data,'79')

    def test_inputs(self):
        for raw in (b'{} extra',b'{"a":0,"a":1}', b'[]', b'{"d":NaN}',
                    b'{"a":1e500}',b'{"a":{"x":0,"x":false}}',b'\xff'):
            with self.assertRaises((ValueError,s.Stop)):s.decode(raw)

    def test_device_identity(self):
        doc=dict(DEVICES,private='do not save this')
        self.assertNotIn(b'private',s.encoded(s.fixed_devices(doc)))
        for kind in ('wifi','bluetooth','sound_cards'):
            with self.assertRaises(s.Stop):
                s.fixed_devices(dict(DEVICES,onboard=dict(DEVICES['onboard'],**{kind:[]})))

    def test_tampering(self):
        for key,val in [
            ('boot','abc'),('trial_rows',23),('suite','aab'),('start',230),('reference',None),
            ('devices.wifi',0),('lanes.cpu.cmdline_flags.panic=10',False),
            ('lanes.cpu.counts.pass',80),('lanes.cpu.checks',[]),
            ('lanes.power.kernel.trial',False),('lanes.power.context.ac_online',0),
            ('lanes.power.context.watchdog.open_timeout','0'),('lanes.power.context.die_mC',82000),
            ('lanes.power.settled',False),('lanes.graphics.failed',['something']),
            ('lanes.graphics.checks',[]),('lanes.graphics.build','58'),
            ('lanes.graphics.runtime.status','reference'),('lanes.media.snapshot.speaker_safety.unlock_param','1'),
            ('lanes.media.platform.uptime_s',600),('lanes.media.pending',['init']),
            ('lanes.inference.checks.boot','default'),('lanes.inference.authorized',True),
            ('lanes.inference.workloads.dsh','permitted'),('lanes.inference.kernel.build',58),
            ('lanes.inference.stack','wrong'),('lanes.inference.checks.gpu','wrong')]:
            snap=copy.deepcopy(self.b)
            cursor=snap
            *path,label=key.split('.')
            for name in path:
                cursor=cursor[name]
            cursor[label]=val
            with self.subTest(key=key), self.assertRaises(s.Stop):
                c.verify(snap,SUITE)

    def test_unsupported_snapshot(self):
        for lane in s.LANES:
            for key,value in (('build','58'),('suite','x'*64),('end',240)):
                with self.subTest(label=key,lane=lane),self.assertRaises(s.Stop):
                    c.verify(dict(self.b,**{key:value}),SUITE)
            lanes=self.b['lanes'].copy()
            del lanes[lane]
            with self.assertRaises(s.Stop):c.verify(dict(self.b,lanes=lanes),SUITE)

    def test_lineage(self):
        suspect=copy.deepcopy(self.b)
        suspect['lanes']['inference']['stack']='0'*64
        other=copy.deepcopy(self.b)
        other['lanes']['media']['snapshot']['packages']['mpv']='new'
        for series in ([self.a,self.a],[self.b,self.a],[self.a,suspect],[self.a,other],
                       [self.a,dict(self.b,reference='x'*64)],[self.a,self.r,self.b],
                       [self.a,dict(self.b,suite='x'*64)]):
            with self.assertRaises(s.Stop):c.lineage(series)

    def test_private_record(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as td,patch.object(c,'RECORDS',Path(td)),patch.object(c,'tools',return_value=SUITE):
            key=c.save(self.a)
            self.assertEqual(c.load(key),self.a)
            with self.assertRaises(FileExistsError):c.save(self.a)
            p=Path(td)/(key+'.json')
            self.assertEqual(p.stat().st_mode&0o777,0o400)
            p.chmod(0o600)
            with self.assertRaises(s.Stop):c.load(key)
            p.write_bytes(s.encoded(self.b))
            p.chmod(0o400)
            for bad in (key,'../'+key,'79-',None):
                with self.assertRaises(s.Stop):c.load(bad)
            p.unlink()
            p.symlink_to(__file__)
            with self.assertRaises(s.Stop):c.load(key)

    def test_return_chain(self):
        for bad in (None,c.token(self.a),'79-'+'0'*64):
            with self.subTest(link=bad),self.assertRaises(s.Stop):
                c.lineage([self.a,self.b,dict(self.r,after_trial=bad)])
        for bad in (dict(self.a,after_trial=c.token(self.b)),dict(self.b,after_trial=c.token(self.b)),
                    dict(self.r,after_trial='79-xxx'),dict(self.r,trial_rows=False),
                    dict(self.r,devices=dict(self.r['devices'],wifi=True))):
            with self.assertRaises(s.Stop):c.verify(bad,SUITE)

    def test_observe_return(self):
        def run(script,*args,**opts):
            name=opts['label']
            if name=='devices':return 0,s.encoded(DEVICES)
            return 0,s.encoded(self.r['lanes'][name])
        with patch.object(c,'tools',return_value=SUITE),patch.object(c,'uptime',return_value=2740),\
             patch.object(c,'machine',return_value=('58','c'*64)),patch.object(c,'guard'),patch.object(c,'run',side_effect=run) as proc:
            for ref,trial in ((None,self.b),(self.a,self.a),(self.a,dict(self.b,reference='1'*64))):
                with self.assertRaises(s.Stop):c.inspect('58','c'*64,ref,trial)
            self.assertEqual(proc.call_count,0)
            snap=c.inspect('58','c'*64,self.a,self.b)
            self.assertEqual(proc.call_count,7)
            self.assertEqual(snap['after_trial'],c.token(self.b))
            c.lineage([self.a,self.b,snap])

    def test_live_flow_in_isolation(self):
        def run(script,*args,**opts):
            name=opts['label']
            if name=='boot identity':return 0,PAST.encode()
            if name=='devices':return 0,s.encoded(DEVICES)
            return 0,s.encoded(self.b['lanes'][name])
        with patch.object(c,'tools',return_value=SUITE),patch.object(c,'uptime',return_value=246),\
             patch.object(c,'machine',return_value=('79','b'*64)),patch.object(c,'guard'),patch.object(c,'run',side_effect=run) as proc:
            with self.assertRaises(s.Stop):c.inspect('79','b'*64)
            self.assertEqual(proc.call_count,0)
            snap=c.inspect('79','b'*64,self.a)
            c.verify(snap,SUITE)
            self.assertEqual(proc.call_count,8)

    def test_compare_probes(self):
        if os.environ.get('BRIDGE_COMPARATORS')!='1':self.skipTest('opt in to comparator subprocesses')
        delta=c.compare([self.a,self.b,self.r])
        self.assertIn('media1',delta)
        self.assertIn('power',delta)


if __name__=='__main__':unittest.main()
