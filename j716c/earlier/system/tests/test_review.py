"""Read-only checks of the summary gate, separate from the experiment suites."""
from pathlib import Path
import sys,unittest,contextlib,io,zipfile,re
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import review as r

class Review(unittest.TestCase):
    def setUp(self):
        self.results=r.frozen('replay.json')
        self.tests=r.frozen('selftest.json')
        self.entries=zipfile.ZipFile(io.BytesIO(r.read(r.pack.OUT))).namelist()
        self.diffs={e:'different' for e in self.entries}
        self.diffs.update({r.ready.PROGRAM:'previous executable','summit/ai/release_once.py':'missing'})
    def test_success(self):
        report=r.run()
        self.assertFalse(report['installed_state_checked'])
        self.assertFalse(report['deployment_authorized'])
        self.assertFalse(report['replayed'])
        self.assertEqual(report['assignments'],76)
        self.assertEqual(report['checkout_differences'],10)
        self.assertEqual(report['results'],len(self.results))
        self.assertEqual(report['tests'],self.tests['verified'])
        self.assertEqual(report['suites'],len(self.tests['suites']))
    def test_no_live_invocation(self):
        with patch.object(r.audit.sp,'check_output',side_effect=AssertionError),\
             patch.object(r.replay,'evaluate',side_effect=AssertionError):
            r.run()
    def test_reject_early_promotion(self):
        with self.assertRaises(ValueError):r.release_diffs(self.entries,{})
        self.diffs.pop(r.ready.PROGRAM)
        with self.assertRaises(ValueError):r.release_diffs(self.entries,self.diffs)
    def test_newer_or_changed_binary(self):
        self.diffs[r.ready.PROGRAM]='different'
        with self.assertRaises(ValueError):r.release_diffs(self.entries,self.diffs)
    def test_repeated_entry(self):
        with self.assertRaises(ValueError):r.release_diffs(self.entries+[self.entries[0]],self.diffs)
    def test_artifact_drift(self):
        with patch.object(r.pack,'artifact',return_value=b'changed'):
            with self.assertRaises(ValueError): r.package()
    def test_incomplete_result_list(self):
        del self.results[next(iter(self.results))]
        with self.assertRaises(ValueError): r.indexes(self.results,self.tests)
    def test_reassigned_checker(self):
        first,second=list(self.results.values())[:2]
        first['verifier']=second['verifier']
        with self.assertRaises(ValueError): r.indexes(self.results,self.tests)
    def test_hashes(self):
        for field in ('result','source'):
            rows=r.frozen('replay.json')
            next(iter(rows.values()))[field]='0'*64
            with self.assertRaises(ValueError):r.indexes(rows,self.tests)
    def test_test_counts(self):
        self.tests['verified']+=1
        with self.assertRaises(ValueError):r.indexes(self.results,self.tests)
        x=next(iter(self.tests['suites'].values()))
        x['tests']=0
        with self.assertRaises(ValueError):r.indexes(self.results,self.tests)
    def test_test_source(self):
        next(iter(self.tests['suites'].values()))['sha256']='a'*64
        with self.assertRaises(ValueError):r.indexes(self.results,self.tests)
    def test_no_rewrite(self):
        r.exact('replay.json',self.results)
        with self.assertRaises(ValueError):r.exact('replay.json',{})
        with patch.object(r,'read',return_value=b'{}'):
            with self.assertRaises(ValueError):r.frozen('replay.json')
    def test_bad_model(self):
        source=r.frozen('dispatch/runtime.json')
        next(iter(source.values()))['settings']['runtime']['effort']='low'
        with patch.object(r.audit,'audit',return_value=source):
            with self.assertRaises(ValueError):r.run()
    def test_report_difference(self):
        import report
        for render,panels,want in ((report.full,12,27),(report.inline,4,10)):
            charts=re.findall(r'<div class="plot">(.*?)</div></div>',render(report.measures()),re.S)
            self.assertEqual(len(charts),panels)
            count=0
            for chart in charts:
                rows=re.findall(r'<span>([^<]+)</span><i aria-hidden="true" style="--w:([0-9.]+)%"></i><b>([0-9.,]+) ([^<]+)</b>',chart)
                self.assertGreaterEqual(len(rows),2)
                self.assertEqual(len(set(r[-1] for r in rows)),1)
                peak=max(float(n.replace(',','')) for _,_,n,_ in rows)
                self.assertEqual(max(float(w) for _,w,_,_ in rows),100)
                # Both the peak and the displayed label may have been rounded.
                for _,w,n,_ in rows:
                    q=10**(-len(n.split('.')[1])) if '.' in n else 1
                    self.assertGreater(float(w),0)
                    self.assertAlmostEqual(float(w)*peak/100,float(n.replace(',','')),delta=q+peak/1e6)
                count+=len(rows)
            self.assertEqual(count,want)
        read=r.read
        with patch.object(r,'read',side_effect=lambda p:b'missing' if p.name=='index.html' else read(p)):
            with self.assertRaises(ValueError):r.publication()
    def test_link_resolution(self):
        p=r.HERE/'README.md'
        self.assertEqual(r.local_links(p,'[one](NEXT.md#intro) [two](https://example.org)'),1)
        for bad in ('missing-document-123','../../../','file:///etc','//outside.example'):
            with self.assertRaises(ValueError):r.local_links(p,'[test]('+bad+')')
    def test_unknown_mode_stops(self):
        with patch.object(r,'run',side_effect=AssertionError),contextlib.redirect_stderr(io.StringIO()):
            for args in (['--attended-build58'],['--install'],['--read-orca'],['--json','--json']):
                self.assertEqual(r.main(args),2)
if __name__=='__main__':unittest.main()
