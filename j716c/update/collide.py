"""Which files of the simulated update already exist here without belonging to any package? pacman would stop on those. Reads only."""
import os,sys,subprocess as sp
W=sys.argv[1]; sim=sys.argv[2]
new={}
for l in open(f'{W}/{sim}'):
    f=l.split()
    if len(f)==4 and f[3].isdigit(): new[f[1]]=(f[0],f[2])
owned={}
for l in sp.run(['pacman','-Ql'],capture_output=True,text=True).stdout.splitlines():
    p,_,x=l.partition(' ')
    if not x.endswith('/'): owned.setdefault(x,set()).add(p)
missing=[];hits=[];cross=[];kernelish=[]
for p,(repo,v) in new.items():
    d=f'{W}/f/x-{repo}.files/{p}-{v}/files'
    if not os.path.exists(d): missing.append(f'{repo}/{p}-{v}'); continue
    for x in open(d):
        x='/'+x.strip()
        if x.endswith('/') or x=='/%FILES%': continue
        if x.startswith(('/boot/','/usr/lib/modules/','/usr/lib/firmware/apple','/etc/pacman')): kernelish.append((p,x))
        if os.path.lexists(x):
            # a path through a symlinked directory is the same file
            r=os.path.join(os.path.realpath(os.path.dirname(x)),os.path.basename(x))
            o=owned.get(x) or owned.get(r)
            if not o: hits.append((p,x))
            elif p not in o and not (o&set(new)): cross.append((p,x,sorted(o)))
print('packages checked',len(new)-len(missing),'no list for',missing)
print('COLLISIONS (file exists, nobody owns it):',len(hits)); [print('  ',*h) for h in hits[:40]]
print('owned by a package that is not being updated:',len(cross)); [print('  ',*c) for c in cross[:20]]
print('boot, module or pacman files in the update:',len(kernelish)); [print('  ',*k) for k in kernelish[:20]]
