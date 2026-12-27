"""Run the multi-question control flow against fake tokens, including mixed stop times."""
import sys,unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'qwen'))
import verified
sys.path.insert(0,str(verified.Q))
import parallel
class Toy:
    budget=16
    def __init__(self,answers):
        self.observed=[]
        self.answers=iter(answers)
        self.reset()
    def forward(self,rows):
        self.observed.append(rows)
        return next(self.answers)
    def reset(self):
        self.history=[]
        self.cache={}
    def eval(self,*args):pass
    def argmax(self,row,axis):return SimpleNamespace(tolist=lambda:row)
    def isfinite(self,v):return True
    def all(self,v):return SimpleNamespace(item=lambda:v)
class Batch(unittest.TestCase):
    def run_case(self,answers,count=4,pause=lambda:None):
        m=self.model=Toy(answers)
        state=SimpleNamespace(owner=m,tokens=(8,9),state=())
        return parallel.group(m,m,state,[[8,9,4],[8,9,5]],count,pause)
    def test_early_stop(self):
        self.assertEqual(self.run_case([[2,248044],[1,6],[248046,7]]),[([2,1],True),([],True)])
        self.assertEqual(self.model.observed,[[[4],[5]],[[2],[248044]],[[1],[248044]]])
        self.assertEqual(self.model.history,[])
    def test_limit(self):
        self.assertEqual(self.run_case([[1,4],[248046,0]],2),[([1],True),([4,0],False)])
    def test_wrong_tokens(self):
        for row in ([2],[-2,3],[1,248320],[2,None]):
            with self.assertRaises(ValueError):self.run_case([row])
            self.assertEqual(self.model.history,[])
    def test_cancelled(self):
        def interrupt():raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):self.run_case([],pause=interrupt)
    def test_shape_or_owner(self):
        m=Toy([])
        state=SimpleNamespace(owner=m,tokens=(8,9),state=())
        for rows in ([[8,9,1]],[[8,9,1],[8,9,1,1]],[[8,9,4],[9,9,5]],[[8,9,1]]*5):
            with self.assertRaises(ValueError):parallel.group(m,m,state,rows,4,lambda:None)
        with self.assertRaises(ValueError):parallel.group(m,Toy([]),state,[[8,9,4],[8,9,2]],4,lambda:None)
if __name__=='__main__':unittest.main()
