"""Create two uninstrumented local builds from unchanged b10280 callers."""
from pathlib import Path
import difflib
HERE=Path(__file__).resolve().parent
SRC=Path.home()/'eyelinux/benchmarks/match/prefix'
OUT=Path.home()/'eyelinux/build/night/greedy'
def convert(src,a,b,new):
    s=src.read_text()
    assert s.count(a)==1
    start=s.index(a)
    end=s.index(b,start)
    v='#include "greedy.h"\n'+s[:start]+new+s[end:]
    (OUT/src.name).write_text(v)
    (HERE/(src.stem+'.patch')).write_text(''.join(difflib.unified_diff(s.splitlines(True),v.splitlines(True),'a/'+src.name,'b/'+src.name)))
if __name__=='__main__':
    OUT.mkdir(mode=0o700,exist_ok=True)
    convert(SRC/'prefix.cpp','        llama_token best = 0;', '        return best;', '''        const int best = eyelinux::select_token(scores, vocab_size);
        require(best >= 0, "non-finite logits");
''')
    convert(HERE.parent/'before/complete.cpp','            llama_token best=0;', '            if (llama_vocab_is_eog', '''            llama_token best=eyelinux::select_token(l,vocab);
            check(best>=0,"nonfinite logits");
''')
