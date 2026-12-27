from pathlib import Path
import difflib
HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'before/reuse-live'
def edit(s,old,new):
    if s.count(old)!=1:raise ValueError('expected one variant '+old[:60])
    return s.replace(old,new)
def source():
    src=Path.home()/'eyelinux/build/night/greedy/complete.cpp'
    s=src.read_text()
    s=edit(s,'bool reuse=false, verify=false;', 'bool reuse=false, verify=false, batch=false;')
    s=edit(s,'void run(const char *path, options o) {','#include "four.h"\n\nvoid run(const char *path, options o) {')
    s=edit(s,'    cp.n_threads=cp.n_threads_batch=6;','''    cp.n_threads=cp.n_threads_batch=6;
    if (o.batch) {
        four::run(m,cp,batch,voc,n,o.limit,size,o.verify);
        return;
    }''')
    s=edit(s,'void selftest() {','void selftest() {\n    four::tests();')
    s=edit(s,'LOCAL.gguf [--reuse]','LOCAL.gguf [--reuse|--batch]')
    s=edit(s,'            if (a=="--reuse") o.reuse=true;', '''            if (a=="--reuse") o.reuse=true;
            else if (a=="--batch") o.batch=true;''')
    s=edit(s,'        check(!o.verify || o.reuse,"--verify requires --reuse");','''        check(!(o.reuse && o.batch),"choose --reuse or --batch");
        check(!o.verify || o.reuse || o.batch,"--verify requires --reuse or --batch");''')
    return s
def launcher():
    s=(BASE/'local.py').read_text()
    s=edit(s,"    parser.add_argument('--reuse',action='store_true')","""    policy = parser.add_mutually_exclusive_group()
    policy.add_argument('--reuse',action='store_true',help='share the exact common prefix sequentially')
    policy.add_argument('--batch',action='store_true',help='evaluate exactly four related prompts together, with whole-prompt fallback for incompatible shapes')""")
    s=edit(s,"        args.reuse = args.verify = True","        args.reuse, args.verify = not args.batch, True")
    s=edit(s,"(not args.verify or args.reuse)","(not args.verify or args.reuse or args.batch)")
    s=edit(s,"    if args.reuse: argv.append('--reuse')","    if args.reuse: argv.append('--reuse')\n    if args.batch: argv.append('--batch')")
    s=edit(s,"x['compared']==bool(q)","x['compared']==(args.batch or bool(q))")
    s=edit(s,"        print('Passed 4 synthetic prompts. Follow-ups matched 15 whole-prompt token IDs.')","""        if args.batch:
            check(all(r['strategy']=='four' for r in rows),'unexpected batch fallback')
            print('Passed 4 synthetic prompts. All 20 batched IDs matched independent answers.')
        else:
            print('Passed 4 synthetic prompts. Follow-ups matched 15 whole-prompt token IDs.')""")
    return s
if __name__=='__main__':
    out=Path.home()/'eyelinux/build/night/batch'
    out.mkdir(parents=True,exist_ok=True,mode=0o700)
    for name,s in [('complete.cpp',source()),('local.py',launcher())]:
        (out/name).write_text(s)
        original=(BASE/name).read_text()
        (HERE/(name+'.patch')).write_text(''.join(difflib.unified_diff(original.splitlines(True),s.splitlines(True),'a/'+name,'b/'+name)))
    (out/'session_lock.py').write_text((BASE/'session_lock.py').read_text())
    for f in (HERE/'four.h',HERE.parent/'greedy/greedy.h'):
        (out/f.name).write_bytes(f.read_bytes())
