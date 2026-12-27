"""Exercise the actual client and one unprivileged FFmpeg job, with only simulated CPU requests."""
from pathlib import Path
import sys,tempfile
from unittest.mock import patch
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import tests,combined as c,balanced as b,compare,lab
def run():
    lab.signals()
    for i in range(0,len(c.ORDER),3):assert set(c.ORDER[i:i+3])==set('ABC')
    assert all(sum(i+1 for i,v in enumerate(c.ORDER)if v==k)==26 for k in 'ABC')
    with lab.acquire(),tempfile.TemporaryDirectory()as d:
        c.check()
        read=c.evidence
        sample=b.guard.sample
        path=Path(d)/'state'
        path.write_text('safe')
        def mode():return path.read_text() or 'safe'
        def limits():return b.guard.PLAN.get(mode(),b.BASE)
        def sensor():
            state=sample()
            state['requested_khz']=2100000 if mode()=='safe' else int(mode())*1000
            return state
        def measure(m,r):
            assert all(q['request']==2100000 and tuple(q['maximum'])==b.BASE for q in m)
            assert mode()=='safe'
            label=r['mode']
            _,(_,start),(_,stop)=r['events']
            # Only this copy is annotated. The raw meter is hardware data and must
            # show stock the entire time. No simulated data in the real analysis.
            fake=[dict(v,request=int(label)*1000,maximum=b.guard.PLAN[label]) if start<=v['t']<stop else v for v in m]
            return read(fake,r)
        def fake(mode):return tests.simulation(d,mode,24)[0]
        with patch.object(compare,'authorize',side_effect=fake)as cmd,patch.object(b.guard,'limits',side_effect=limits),patch.object(b.guard,'sample',side_effect=sensor),patch.object(c,'evidence',side_effect=measure):
            live=b.Live(print)
            with lab.Session('simulated')as meter:
                r=c.case(meter,'C',live)
                cmd.assert_called_once_with('2652')
                assert r['restored'] and mode()=='safe'
                print('Simulation only. All samples at stock. Original video and client transitions confirmed.')
                meter.record(simulated=True,job=r['job'],trigger_log=r['events'])
                meter.done()
if __name__=='__main__':run()
