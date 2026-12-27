"""Exercise the independent audio checks with corrupt records and positive controls."""
from pathlib import Path
import copy,json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import verify_audio as v
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs=v.records()
    def test_evidence(self):
        self.assertEqual(v.verify(self.docs),json.loads(v.read(v.HERE/'graph-results.json')))
    def test_duplicate(self):
        with self.assertRaises(ValueError):v.verify(self.docs+[self.docs[0]])
    def test_missing(self):
        with self.assertRaises(ValueError):v.verify(self.docs[:-1])
    def changed(self,case,what,where='sample'):
        d=copy.deepcopy(next(q for q in self.docs if q['case']==case and q['valid']))
        job=d['run']['jobs'][0]
        o={'sample':job['result']['sample'],'result':job['result'],
           'scope':job['inside']['limits'],'guard':d['rows'][0]}[where]
        o.update(what)
        rows=[d if row['stamp']==d['stamp'] else row for row in self.docs]
        with self.assertRaises(ValueError):v.verify(rows)
    def test_stalled(self):
        self.changed('pulse-api-quiet-start',dict(progress_before_add=False))
    def test_crossed(self):
        self.changed('pulse-api-quiet-start',dict(wrong_windows=1))
    def test_silenced(self):
        self.changed('pulse-api-quiet-hot',dict(usb_windows=0))
    def test_wrong_mic(self):
        self.changed('capture-pin',dict(pinned_from=['sim.speakers']))
    def test_default(self):
        self.changed('pulse-api-quiet-hot',dict(default_speaker_returned=False))
    def test_live_idle(self):
        self.changed('pulse-api-quiet-hot',dict(idle={'sim.bridge':'running'}))
    def test_no_positive_tone(self):
        self.changed('pulse-pin',dict(control_windows=0))
    def test_ref_drift(self):
        self.changed('pulse-pin',dict(digest='0'*64),'result')
    def test_swappable(self):
        self.changed('pulse-pin',{'memory.swap.max':1},'scope')
    def test_unplug(self):
        self.changed('capture-pin',dict(ac=0),'guard')
    def test_missed_leak(self):
        self.changed('pulse-base',dict(wrong_windows=0))
if __name__=='__main__':unittest.main()
