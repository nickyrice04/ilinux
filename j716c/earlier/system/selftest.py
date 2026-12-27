"""A fixed allowlist of offline tests. No test discovery or lab launches."""
import json,sys,re,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import replay
HERE=replay.HERE
SUITES="""
checks/test_audio_replay
checks/build-input/test_score
checks/build-input/test_tails
checks/cachebuild/test_check
checks/cachebuild/hints/test_hints
checks/cachebuild/hints/peaks/test_score
checks/colours/test_colours
checks/colours/functions/test_verification
checks/desktop/test_audit
checks/desktop/bar/test_check
checks/glcompile/test_inputs
checks/headset/test_check
checks/health/test_check
checks/health/preview/test_preview
checks/history/test_history
checks/keymap/test_checks
checks/keymap/seals/test_seals
checks/keymap/edges/test_edges
checks/movies/test_check
checks/open/test_open
checks/open/final/test_final
checks/panel/test_panel
checks/panel/test_followup
checks/parking/test_parking
checks/pinlab/test_replay
checks/release/test_release
checks/selector/test_check
checks/settled/test_protocol
checks/shader/test_shader
checks/startup/test_startup
checks/startup/mixed/test_mix
dispatch/test_archive
energyreview/trial/test_collect
energyreview/trial/precision/test_timing
neural/tiles/test_tiles
qos/ninja/project/budget/test_evidence
tools/transition/test_compare
webtiming/clock/test_clock
"""
LOAD=r'''
import unittest,importlib.util
p=sys.argv[0]
spec=importlib.util.spec_from_file_location('eyelinux_selected_test',p)
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
spec.loader.exec_module(module)
tests=unittest.defaultTestLoader.loadTestsFromModule(module)
result=unittest.TextTestRunner(verbosity=0).run(tests)
if not result.wasSuccessful() or result.skipped or result.expectedFailures or not result.testsRun:
    sys.exit(2)
print('eyelinux-tests='+str(result.testsRun))
'''
def test():
    run=replay.CHILD
    line="runpy.run_path(sys.argv[0],run_name='__main__')"
    if run.count(line)!=1:raise ValueError('runner')
    replay.CHILD=run.replace(line,LOAD)
    table={}
    failures=0
    try:
        for name in SUITES.split():
            p=HERE/(name+'.py')
            try:
                out=replay.evaluate(p,())
                val=re.search(rb'eyelinux-tests=(\d+)\n$',out)
                if not val or name in table:raise ValueError('output')
                table[name]=dict(tests=int(val[1]),sha256=replay.sha(p.read_bytes()))
            except (ValueError,OSError,subprocess.SubprocessError) as e:
                print(name,e,file=sys.stderr)
                failures+=1
    finally:replay.CHILD=run
    count=sum(v['tests'] for v in table.values())
    print(len(table),'suites',count,'passed',failures,'suites rejected',file=sys.stderr)
    if failures:raise SystemExit(1)
    return dict(verified=count,suites=table)
if __name__=='__main__':
    if len(sys.argv)!=1:raise SystemExit('no arguments')
    print(json.dumps(test(),indent=2,sort_keys=True))
