"""Derive optional additive overrides from the exact installed response build."""
import difflib,hashlib,importlib.util,sys
from pathlib import Path
D=Path(__file__).resolve().parent
def import_file(name,file):
    spec=importlib.util.spec_from_file_location(name,file)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
response=import_file('response_source',D.parent/'response/build.py')
base=import_file('response_setup',D.parent/'response/bootstrap.py')
def sub(s,a,b):
    if s.count(a)!=1:raise RuntimeError('unexpected code in baseline')
    return s.replace(a,b)
def assemble():
    original=[response.render(),response.smart()]
    if tuple(base.digest(s.encode()) for s in original)!=base.PINS[:2]:raise RuntimeError('response code changed')
    thermal,load=original
    src=(D/'demand.py').read_text()
    load=sub(load,'BASE, 2304, 2652, 2964))','BASE, 2304, 2652, 2964, 3240, 3696, 4044, 4308, 4608))')
    load=sub(load,'class Governor:',src+'\nclass Governor:')
    load=sub(load,'        self.choice = None','        self.light = Light()\n        self.choice = None')
    load=sub(load,'    def set(self, target, reason):',
        '    def set(self, target, reason):\n        if target<=2964:self.light.release(CLOCK(),.6)')
    load=sub(load,"        return self.set(target, 'pinned idle'",
        """            if target==2964 and code==b'H':
                target=self.light.limit(CLOCK(),self.policy,target,code,busy,top,max(temperature,raw),self.hot)
        return self.set(target, 'pinned idle'""")
    extra=(D/'limit.py').read_text()
    thermal=sub(thermal,'class EarlyWake:',extra+'\nclass EarlyWake:')
    thermal=sub(thermal,'        new, cool, hold_until, event = decide(',
        '        requested = ey_light(REQUEST,requested,paths,t)\n        new, cool, hold_until, event = decide(')
    thermal=sub(thermal,'if cap<requested and ey_guarded(request,requested):\n                        wait = EY_INTERVAL',
        'if (cap<requested or requested in EY_LIGHT) and ey_guarded(request,requested):\n'
        '                        wait = .065 if requested in EY_LIGHT else EY_INTERVAL')
    thermal=sub(thermal,'if ey_guarded(request,current) or (requested in EY_HIGH and current==EY_BASE):\n                            wait = EY_INTERVAL',
        'if ey_guarded(request,current) or (requested in EY_HIGH and current==EY_BASE):\n'
        '                            wait = .065 if current in EY_LIGHT or requested in EY_LIGHT else EY_INTERVAL')
    for s in (thermal,load):compile(s,'<optional per-thread policy>','exec')
    return thermal.encode(),load.encode(),(D/'80-eyelinux-thermal.conf').read_bytes(),(D/'80-eyelinux-light.conf').read_bytes()
if __name__=='__main__':
    files=assemble()
    print(tuple(base.digest(x) for x in files))
    for prev,content,label in zip((response.render(),response.smart()),files,('thermal','cpu')):
        delta=difflib.unified_diff(prev.splitlines(True),content.decode().splitlines(True),fromfile=label+'-response',tofile=label+'-light')
        (D/(label+'.diff')).write_text(''.join(delta))
