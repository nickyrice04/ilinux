"""Break one rule at a time, in memory only. The tests must notice every one."""
import io, sys, types, unittest
from pathlib import Path
H=Path(__file__).resolve().parent
src={n:(H/f'{n}.py').read_text() for n in ('policy','replay','test_panel')}
F=[('policy','if now < due - LEAD:','if now < due + LEAD:'),
   ('policy','if due is None or due + pace < now:','if due is None:'),
   ('policy','shown = max(shown, self.last + FAST)','pass'),
   ('policy',"changes += fast is not None","changes += 0"),
   ('policy',"'window': share * (not recent)","'window': share"),
   ('replay','- rest * (end - start + tail)','- rest * (end - start)'),
   ('replay','total += (hi - lo) * (x[key] + f * (y[key] - x[key]))','total += (hi - lo) * x[key]')]
def go(edit):
    mods={}
    for n in ('policy','replay','test_panel'):
        t=src[n]
        if edit and edit[0]==n:
            assert t.count(edit[1])==1,edit; t=t.replace(edit[1],edit[2])
        m=types.ModuleType(n); m.__file__=str(H/f'{n}.py'); sys.modules[n]=m
        exec(compile(t,m.__file__,'exec'),m.__dict__); mods[n]=m
    r=unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromModule(mods['test_panel']))
    return len(r.failures)+len(r.errors)
print('clean',go(None))
for f in F: print('caught' if go(f) else 'MISSED',f[1][:50])
