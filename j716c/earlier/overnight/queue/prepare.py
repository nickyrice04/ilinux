"""Generate two isolated pace builds with a single sampled completion per four chains."""
from pathlib import Path
import difflib,hashlib
HERE=Path(__file__).resolve().parent
ROOT=Path.home()/'eyelinux'
SRC=ROOT/'benchmarks/match'
OUT=ROOT/'build/night/pace'

def edit(s,old,new):
    if s.count(old)!=1:raise ValueError('unrecognized code')
    return s.replace(old,new)
def checked(file,expected):
    data=(SRC/file).read_bytes()
    if hashlib.sha256(data).hexdigest()!=expected:raise ValueError('reference changed')
    return data.decode()
def make():
    checked('submit/vulkan.c','4e8fea080b02046b04f412cfc42ef5ada0a30ba03fbdb4cf99470836b3d637bb')
    code=checked('pace.c','a758a02cbff673893bc562c619772bb98ee58c1df4277511e939d98cc26a8c79')
    s=edit(code,'#include "submit/vulkan.c"','#define MATCH_TILES 4\n#include "submit/vulkan.c"')
    s=edit(s,'#undef main','#undef main\n#include "queue.h"')
    s=edit(s,'    Worker workers[MAX_WORKERS]={0};','''    if(chains==4)prepare_group(dev,info.mapping,reference,words);
    Worker workers[MAX_WORKERS]={0};''')
    s=edit(s,'            for (unsigned i=0;i<chains;++i) {','''            if(chains==4) {
                elapsed=perform_group(dev,info.mapping,reference,words,serviced%2,tick);
                submitted+=4;
            } else for (unsigned i=0;i<chains;++i) {''')
    s=edit(s,'        if (chains && submitted) verify(reference[(submitted-1)%2],info.mapping,words);',
      '''        if (chains==4 && serviced)verify(reference[1],slot(info.mapping,words,3,(serviced-1)%2),words);
        else if (chains && submitted) verify(reference[(submitted-1)%2],info.mapping,words);''')
    s=edit(s,'    if (dev) close_device(dev);','''    if(chains==4 && serviced)verify_group(info.mapping,reference,words,(serviced-1)%2);
    if (dev) close_device(dev);''')
    (HERE/'pace.patch').write_text(''.join(difflib.unified_diff(code.splitlines(True),s.splitlines(True),'a/pace.c','b/pace.c')))
    (OUT/'group.c').write_text(s)
if __name__=='__main__':make()
