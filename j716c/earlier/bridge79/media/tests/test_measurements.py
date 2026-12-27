"""Check the video report decisions using only tiny local files and synthetic numbers."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_cage import DENIED, control, live, no_live


def report(example, name, build, checks, measured):
    suite = live.SUITES[name]()
    nodes = {engine:f'/dev/video{i+5}' for i,engine in enumerate(suite.engines)}
    if name == 'avd':
        nodes['avd-media'] = '/dev/media3'
    passed = {feature:live.metrics.verdict(rows) for feature,rows in checks.items()}
    ok = all(passed.values())
    jobs = {j.name:dict(rc=0,seconds=.1,irq_delta=5 if j.irq else None) for j in suite.jobs}
    tools = {str(k).replace(str(Path.home()),'~'):v or 'a'*64 for k,v in suite.tools.items()}
    return json.loads(json.dumps(live._finite(dict(example,suite=name,build=build,nodes=nodes,
               release=control.R79 if build=='79' else control.R58,checks=checks,measured=measured,
               passed=passed,exit=int(not ok),verdict='pass' if ok else 'fail',jobs=jobs,tools=tools)),
               allow_nan=False))


class Reports(unittest.TestCase):
    def setUp(self):
        self.f = control.Live()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.assertEqual((live.FRAME422,live.FRAME420),(128,48))
        self.assertTrue(live.INCIDENT_HOLD)
        self.base = self.f.run_doc('58',{'prores-encode':True,'prores-decode':True},{},['c','d'])
        self.row = json.loads(json.dumps(dict(self.base,build='79',release=control.R79)))
        self.w = control.tmpdir(self)

    def compare(self, wanted, before, after):
        summary, rc = live.compare(before,after)
        self.assertEqual(rc,wanted,summary)

    def reject(self, before, after, *changes):
        self.compare(0,before,after)
        for fields,value in changes:
            with self.subTest(path=fields,value=value):
                altered=copy.deepcopy(after)
                target=altered
                for key in fields[:-1]:
                    target=target[key]
                target[fields[-1]]=value
                self.compare(2,before,altered)

    def test_changed_scores(self):
        self.reject(self.base,self.row,
            (['measured','quality','apple','ssim_all'],0.03),
            (['measured','quality','software','psnr_avg'],94.5),
            (['checks','prores-encode',4,'limits','ssim_all'],0.08),
            (['checks','prores-encode',4,'psnr_y'],0),
            (['checks','prores-encode',5,'apple','ssim_y'],True),
            (['checks','prores-decode',3,'psnr_min'],42),
            (['measured','quality','decode','psnr_y'],False))

    def test_inconsistent_bit_exact(self):
        self.reject(self.base,self.row,
            (['measured','decode_bit_exact'],False),
            (['measured','decode_bit_exact'],1),
            (['measured','decode_first_mismatch'],17),
            (['measured','decode_first_mismatch'],0))
        for d in (self.row['measured']['quality']['decode'],self.row['checks']['prores-decode'][3]):
            d.update(psnr_min=55,psnr_avg=58)
        self.compare(2,self.base,self.row)

    def test_inconsistent_stream(self):
        self.reject(self.base,self.row,
            (['checks','prores-encode',2,'stream','codec_name'],'other'),
            (['checks','prores-encode',2,'stream','width'],1920),
            (['checks','prores-encode',2,'stream','nb_read_frames'],'13'),
            (['checks','prores-encode',6,'bytes'],[10101010,1]),
            (['checks','prores-encode',6,'ratio'],1.5),
            (['checks','prores-encode',6,'bytes'],[True,True]),
            (['checks','prores-encode',6,'bytes'],[10**9,11*10**8]))

    def test_bad_timing(self):
        self.reject(self.base,self.row, (['elapsed_s'],0.1), (['jobs','decode-apple','seconds'],5))
        self.row['elapsed_s']=.99  # 10 jobs, the worst permitted rounding
        self.compare(0,self.base,self.row)

    def test_equal_lies_dont_pass(self):
        for d in (self.base,self.row):
            d['checks']['prores-encode'][4]['ssim_all']=.2
            d['checks']['prores-encode'][5]['apple']['ssim_all']=.2
            d['measured']['quality']['apple']['ssim_all']=.2
        self.compare(2,self.base,self.row)

    def test_observed_drop(self):
        self.row = self.f.run_doc('79',{'prores-encode':False,'prores-decode':True},
                                  {'apple':dict(psnr_min=39.99,psnr_avg=49.99)},['c','d'])
        self.compare(1,self.base,self.row)
        self.row['checks']['prores-encode'][4]['ok']=True
        self.row.update(verdict='pass',exit=0,passed=self.base['passed'])
        self.compare(2,self.base,self.row)

    def build(self, name, runtime, m=None):
        checks, measured = live.SUITES[name]().evaluate(runtime,self.w,m)
        return tuple(report(self.base,name,b,checks,measured) for b in ('58','79'))

    def play(self,log='[vd] Opening decoder prores_apr'):
        for name in ('hwplay.yuv','swplay.yuv'):
            (self.w/name).write_bytes(b'x'*128*12)
        return self.build('prores-play', self.f.fake(extra={
            'play-apple':dict(rc=0,stderr=log,irq_delta=5),
            'quality-play':dict(rc=0,stderr='SSIM Y:1 All:1 PSNR y:inf average:inf min:inf')}))

    def test_playback(self):
        a,b=self.play()
        self.reject(a,b,
            (['measured','apr_in_log'],False), (['measured','fallback_in_log'],True),
            (['measured','fallback_in_log'],0), (['measured','play_first_mismatch'],False),
            (['checks','prores-play',4,'psnr_avg'],0))
        _,fail=self.play('prores_apr falling back')
        self.compare(1,a,fail)
        del b['measured']['apr_in_log']
        self.compare(2,a,b)

    def ave(self, size=45000):
        (self.w/'ave.h264').write_bytes(b'-'*size)
        (self.w/'ave.json').write_text(json.dumps({'streams':[dict(codec_name='h264',width=1280,
                                                               height=720,nb_read_frames='24')]}))
        r=self.f.fake()
        for key in ('quality-apple','quality-software'):
            r[key]['stderr']=control.stderr(.98,'43')
        return self.build('ave',r)

    def test_ave(self):
        a,b=self.ave()
        self.reject(a,b,
            (['checks','ave-h264',6,'bytes'],1), (['checks','ave-h264',6,'ratio'],.44),
            (['checks','ave-h264',2,'stream','codec_name'],'prores'),
            (['measured','quality','software','psnr_avg'],75),
            (['checks','ave-h264',4,'ssim_all'],.998))
        _,fail=self.ave(37499)  # rounds to 0.050 on display, actually below 5%
        self.compare(1,a,fail)

    def avd(self, broken=None):
        r={}
        for codec in live.AVD_CODECS:
            r['decode-apple-'+codec]=dict(rc=0,irq_delta=5)
            for mode in ('hw','sw'):
                tail=b'y' if (codec==broken and mode=='hw') else b'x'
                (self.w/f'{mode}-{codec}.yuv').write_bytes(b'x'*(48*24-1)+tail)
        return self.build('avd',r)

    def test_avd(self):
        a,b=self.avd()
        self.reject(a,b,
            (['measured','hevc','frames'],13),
            (['measured','h264','bit_exact'],1),
            (['checks','avd-decode',11,'first_mismatch'],0),
            (['measured','vp9','bit_exact'],False))
        for codec in live.AVD_CODECS:
            _,fail=self.avd(codec)
            self.assertIs(fail['measured'][codec]['bit_exact'],False)
            self.compare(1,a,fail)
        _,fail=self.avd('vp9')
        self.assertEqual(fail['checks']['avd-decode'][-1]['first_mismatch'],23)
        self.compare(1,a,fail)
        for bad in (None,-1,24,False,1.5):
            fail['checks']['avd-decode'][-1]['first_mismatch']=bad
            self.compare(2,a,fail)

    def test_saved_first_reference_has_scores_but_lacks_limits(self):
        path = live.MEDIA/'evidence/live-prores-b58-20261221T191854Z.json'
        first = json.loads(live.bounded.text(path))
        self.assertTrue(live._replay(first))
        self.assertNotIn('containment', first)
        self.compare(2,first,self.row)

    def test_production_hold(self):
        with patch.object(live.cage,'command',side_effect=AssertionError('no scope')):
            with self.assertRaises(live.guard.GuardError):
                live.supervise('prores','example',True)


if __name__ == '__main__':
    sys.addaudithook(no_live)
    selected = [control.Live(name) for name in (
        'test_prores_evaluation','test_prores_false_passes','test_play_requires_apple_decoder_in_log',
        'test_avd_bit_exact_required','test_incomplete_reports_cannot_compare','test_compare_runs')]
    suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(Reports),*selected])
    result=unittest.TextTestRunner().run(suite)
    raise SystemExit(bool(DENIED or not result.wasSuccessful() or result.skipped))
