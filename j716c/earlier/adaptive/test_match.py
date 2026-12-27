"""Verify the checker accepts the pinned Linux controls and rejects a mismatched job."""
import json,sys,unittest
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import match as m
class Controls(unittest.TestCase):
    def test_dedicated_repeats(self):
        order=list(m.schedule('fma','SH',15))
        self.assertEqual(len(order),60)
        for n in (1,18):
            for k in 'HS':
                self.assertEqual(sum(x[2:]==(k,'fma',n) for x in order),15)
        with self.assertRaises(RuntimeError):list(m.schedule('fma','SH',16))
    def original(self,op,n,i=1):
        raw=Path.home()/'eyelinux/build/match/raw'
        data=(raw/f'e1-memory/stream-{n}.out' if op=='stream' else raw/f'e1-peak/{op}-{n}-{i}.out')
        return dict(argv=m.work(op,n),value=data.read_text())
    def test_original_peak(self):
        for op,n in m.ONE+m.MANY:
            for i in range(1,6):
                with self.subTest(op=op,n=n,i=i):
                    self.assertIn(f'{op} {n}T',m.result(self.original(op,n,i),op,n))
    def test_original_stream(self):
        for op,n in m.STREAM:self.assertEqual(len(m.result(self.original(op,n),op,n)),4)
    def test_wrong_arguments(self):
        job=self.original('fma',18)
        job['argv'][5]='1.5'
        with self.assertRaises(RuntimeError):m.result(job,'fma',18)
    def test_wrong_results(self):
        job=self.original('intmix',6)
        for key,val in [('kernel','fma'),('threads',18),('reps',2),('unit','MHz'),('aggregate_median',float('nan'))]:
            x=json.loads(job['value']);x[key]=val
            with self.assertRaises(RuntimeError):m.result(dict(job,value=json.dumps(x)),'intmix',6)
    def test_extra_stream(self):
        job=self.original('stream',1)
        job['value']+=job['value']
        with self.assertRaises(RuntimeError):m.result(job,'stream',1)
    def test_pairs_reverse(self):
        for name,cases in m.JOBS.items():
            order=list(m.schedule(name,'SH',4))
            self.assertEqual(len(order),8*len(cases))
            for op,n in cases:
                actual=''.join(x[2] for x in order if x[3:]==(op,n))
                self.assertIn(actual,('SHHSSHHS','HSSHHSSH'))
if __name__=='__main__':unittest.main()
