"""Independent offline recovery-gate tests. Never touch CPU controls."""
from pathlib import Path
import sys,unittest,json
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import experiment as ex
class Windows(unittest.TestCase):
    def setUp(self):
        self.job=dict(end=100.)
        self.rows=[dict(t=100+i/8,busy=.5,applied=2100,request=2100,high=[1992,1992,1980])
                    for i in range(100)]
    def trial(self,n=None):
        return ex.disturbed(self.rows if n is None else self.rows[:n],self.job)
    def test_no_overlap(self):
        self.assertFalse(self.trial())
    def test_job_tail(self):
        for row in self.rows[:12]+self.rows[57:]:row['busy']=16.
        self.assertFalse(self.trial())
    def test_new_work(self):
        for i in range(23,26):self.rows[i]['busy']=3.1
        self.assertFalse(self.trial())
        self.rows[26]['busy']=2.5
        self.assertEqual(self.trial(),'concurrent work in recovery')
    def test_new_clock(self):
        self.rows[56]['request']=2652
        self.assertEqual(self.trial(),'new request at recovery boundary')
    def test_incomplete(self):
        with self.assertRaises(RuntimeError):self.trial(26)
    def test_back_to_back(self):
        self.assertGreater(ex.REST,30)
        self.assertEqual(len(ex.ORDERS['full']),4)
        for kind,order in ex.ORDERS['full']:
            self.assertEqual(order.count('0'),order.count('1'))
            self.assertEqual(sum(i for i,c in enumerate(order) if c=='1'),
                             sum(i for i,c in enumerate(order) if c=='0'))
if __name__=='__main__':unittest.main()
