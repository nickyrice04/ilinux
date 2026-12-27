"""Record integrity tests using the two archived 09:08 controls and corrected 09:16 rows."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import replay
sys.addaudithook(replay.audit)
sys.path.insert(0,str(HERE.parent / 'tools'))
import runner as R

RUNS = R.C.GRAPHICS / 'runs'
NATIVE = ('glmatrix-sysnative-20261221-090837','glmatrix-retest-sysnative-20261221-091615')
ZINK = ('glmatrix-syszink-20261221-090833','glmatrix-retest-syszink-20261221-091613')
TAG = '4.6 (Core Profile) Mesa 26.3.0-devel (git-' + R.C.VERSION_SHA + ')'


def archive(names):
    control, repeat = [(RUNS / n / 'stdout.txt').read_text() for n in names]
    original, rows = R.parse_glmatrix(control)
    rows.update(R.parse_glmatrix(repeat)[1])
    # Neither run claimed to be private. Substitute a tag in memory to isolate record checks.
    return dict(original,version=TAG), rows, control


class Scenes(unittest.TestCase):
    def setUp(self):
        self.head, self.good, self.control = archive(ZINK)

    def test_corrected_controls(self):
        for files,expected in ((NATIVE,7),(ZINK,0)):
            head,rows,_ = archive(files)
            self.assertEqual(len(rows),37)
            self.assertEqual(sum(row['status']=='fail' for row in rows.values()),expected)
            R.complete_matrix(head,rows,'',int(expected!=0))
            keys = ('copies','queries_sync')
            R.complete_matrix(head,{k:rows[k] for k in keys},','.join(keys),int(expected!=0))

    def test_false_pass_caught(self):
        _,old = R.parse_glmatrix(archive(NATIVE)[2])
        self.assertEqual(old['copies']['status'],'pass')
        self.assertEqual(old['copies']['clear_buffer_bad_words'],128)
        with self.assertRaisesRegex(SystemExit,'clear proof'):
            R.complete_matrix(self.head,old,'',1)

    def test_corrected_controls_have_no_private_tag(self):
        head,_ = R.parse_glmatrix(self.control)
        with self.assertRaisesRegex(SystemExit,'unidentified'):
            R.complete_matrix(head,self.good,'',0)

    def test_no_truncated_replayed_or_reordered_rows(self):
        lines = self.control.splitlines()
        for text in ('',lines[1],'\n'.join(lines+[lines[0]]),'\n'.join(lines+[lines[1]]),
                     lines[0]+'\n{"scene":"copies","scene":"compute_ssbo"}',lines[0]+'\n{"scene":'):
            with self.assertRaises(SystemExit):
                R.parse_glmatrix(text)
        for rows in ({},dict(list(self.good.items())[1:]),dict(reversed(list(self.good.items())))):
            with self.assertRaises(SystemExit):
                R.complete_matrix(self.head,rows,'',0)

    def test_stopped_or_unverified(self):
        for changes in (dict(status='crash'),dict(status='timeout'),dict(status='no-context'),
                        dict(status='pass',checks=[0,0]),dict(checks=[1,1]),dict(checks=[True,0]),
                        dict(sha256=''),dict(checks=[1]),dict(checks=None)):
            rows = dict(self.good,blend=dict(self.good['blend'],**changes))
            with self.assertRaises(SystemExit):
                R.complete_matrix(self.head,rows,'',0)
        for rc in (False,1,-9,None):
            with self.assertRaises(SystemExit):
                R.complete_matrix(self.head,self.good,'',rc)

    def test_missing_query_readback(self):
        for field in ('bad_results','samples_passed','samples_via_query_buffer'):
            query = dict(self.good['queries_sync'])
            del query[field]
            with self.assertRaises(SystemExit):
                R.complete_matrix(self.head,dict(self.good,queries_sync=query),'',0)
        with self.assertRaises(SystemExit):
            R.complete_matrix(self.head,dict(self.good,queries_sync=dict(self.good['queries_sync'],
                              samples_via_query_buffer=0)),'',0)

    def test_invalid_scene_selection_precedes_launch(self):
        with patch.object(R.L,'launch',side_effect=AssertionError), patch.object(R.C,'sha',side_effect=AssertionError):
            for scenes in ('copies,copies','no_such_scene',',copies','queries_sync,'):
                with self.assertRaises(SystemExit):
                    R.glmatrix_variant(Path('/unreachable'),'stock','shim','g17s',scenes)

    def test_campaign_stops_on_timeout_or_missing_status(self):
        for mode in ('shim','gpu'):
            good = dict(run='r',mode=mode,routing={'ok':True,'problems':[]},inventory_after='verified')
            R.after_launch(dict(good,stop=None))
            for rec in (good,dict(good,stop='timeout'),dict(good,stop='output incomplete')):
                with self.assertRaises(SystemExit):
                    R.after_launch(rec)


class Piglit(unittest.TestCase):
    def test_outcome_exit_pair(self):
        for status in ('pass','warn','skip','fail'):
            row = 'PIGLIT: {"result":"'+status+'"}'
            code = int(status=='fail')
            self.assertEqual(R.complete_piglit(row,code),(status,{}))
            for rc in (1-code,-9,None,False):
                with self.assertRaises(SystemExit):
                    R.complete_piglit(row,rc)

    def test_incomplete_or_conflicting(self):
        sub = 'PIGLIT: {"subtest":{"A":"fail"}}\n'
        end = 'PIGLIT: {"result":"pass"}\n'
        for text in ('',sub,sub+end,end+sub,end+end,sub+sub+end,
                     'PIGLIT: {"result":"fail","result":"pass"}',
                     'PIGLIT: {"result":"unknown"}','PIGLIT: {','PIGLIT: []',
                     'PIGLIT: {"result":"pass","bad":NaN}'):
            with self.assertRaises(SystemExit):
                R.complete_piglit(text,0)


if __name__=='__main__':
    result = unittest.main(exit=False).result
    raise SystemExit(bool(replay.forbidden or not result.wasSuccessful() or result.skipped))
