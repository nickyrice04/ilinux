"""Re-run the model-independent and simulated desktop checks without changing live settings."""
import os,re,subprocess,sys,json
from pathlib import Path
D=Path(__file__).resolve().parent
def main():
    tests=sorted((D/'tests').glob('test_*.py'))+[D.parent/'away/tests.py']
    results={}
    for f in tests:
        p=subprocess.run([sys.executable,'-I','-B',f],cwd=f.parent,capture_output=True,timeout=30)
        m=re.search(rb'Ran ([1-9][0-9]*) tests? in ',p.stderr)
        if p.returncode or not m or not p.stderr.strip().endswith(b'OK'):
            sys.stderr.buffer.write(p.stderr)
            raise SystemExit('Failed '+f.name)
        results[str(f.relative_to(D.parent))]=int(m[1])
    print('Passed',sum(results.values()),'tests in',len(results),'isolated suites.')
    summary={'tests':results,'total':sum(results.values())}
    tmp=D/'results/selftest.tmp'
    with tmp.open('x') as f:json.dump(summary,f,indent=2)
    tmp.replace(tmp.with_suffix('.json'))
if __name__=='__main__':
    os.umask(0o077)
    main()
