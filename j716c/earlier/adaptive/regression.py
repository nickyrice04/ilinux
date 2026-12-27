"""Offline tests of the actual emitted service plus installed clients. No service restarts."""
from pathlib import Path
import subprocess as sp,sys,unittest,types,re
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))

def smart():
    from response import build
    import test_policy
    generated=types.ModuleType('emitted_cpu_service')
    exec(compile(build.smart(),'<emitted controller>','exec'),generated.__dict__)
    test_policy.g=generated
    s=unittest.defaultTestLoader.loadTestsFromModule(test_policy)
    result=unittest.TextTestRunner().run(s)
    if not result.wasSuccessful():raise SystemExit(1)

def main():
    base=D.parent
    cases=[
        'adaptive/test_policy.py','adaptive/test_setup.py','adaptive/response/tests.py',
        'adaptive/response/test_setup.py','adaptive/light/tests.py','adaptive/test_available.py',
        'adaptive/test_checkpoint.py','adaptive/test_prompt.py','adaptive/test_match.py','adaptive/test_protocols.py',
        'adaptive/test_decline.py','adaptive/test_daily.py','adaptive/test_acceptance.py',
        'adaptive/cadence/tests.py','adaptive/matrix/test_option.py','adaptive/arrays/tests.py',
        'overnight/tests/test_lock.py','overnight/tests/test_text.py','overnight/tests/test_document.py',
        'overnight/tests/test_parallel.py','overnight/tests/test_recovery.py','auto/test.py',
        'cpu/test_balanced.py','cpu/tests.py']
    total=0
    for name in [*cases,'emitted']:
        args=[str(D/'regression.py'),'--smart'] if name=='emitted' else [str(base/name)]
        runtime=Path.home()/'eyelinux/build/night/qvk/bin/python' if name=='adaptive/arrays/tests.py' else '/usr/bin/python3'
        r=sp.run([runtime,'-I','-B',*args],cwd=base,stdin=sp.DEVNULL,
            stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=90)
        match=re.search(r'Ran (\d+) tests? in ',r.stdout)
        if r.returncode or not match or 'FAILED' in r.stdout:
            print(r.stdout[-2600:],file=sys.stderr)
            raise SystemExit(name+' failed. Inspect the tests.')
        count=int(match.group(1))
        if not count:raise SystemExit('no tests collected')
        total+=count
        print(name,count,flush=True)
    print('Passed',total,'checks across',len(cases)+1,'test runs, including the emitted controller.')
if __name__=='__main__':
    if sys.argv[1:]==['--smart']:smart()
    elif not sys.argv[1:]:main()
    else:raise SystemExit('Invalid arguments')
