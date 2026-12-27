"""Isolated, opt-in x264 compiler comparison on generated frames. No output files."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from lab import *
import encode,re
from analyze import medians,records
ROOT=Path((HERE/'folder').read_text().strip()).resolve()
BUILDS=['native','lto','vec','vec-lto','pgo','pgo-vec']
LD='/lib/ld-linux-aarch64.so.1'
def ff(mode):
    need(ROOT.parent==HOME/'eyelinux/build/night' and ROOT.name.startswith('cpu-encoder.'),'lab dir')
    if mode=='system':return list(encode.FF)
    need(mode in BUILDS+['train'],'unknown build')
    root=ROOT/mode
    lib=root/'run/libx264.so.165'
    digest=(root/'native.sha256').read_text().split()[0]
    need(hashlib.sha256(lib.read_bytes()).hexdigest()==digest and
        [p.name for p in lib.parent.iterdir()]==[lib.name],'changed library')
    args=[LD,'--library-path',str(lib.parent)]
    listed=sp.check_output(args+['--list',encode.FF[0]],timeout=3)
    need(f'libx264.so.165 => {lib} '.encode() in listed,'wrong x264')
    return args+encode.FF
def alter(cmd,**changes):
    v=list(cmd)
    for param,x in changes.items():
        i=v.index('-'+param.replace('_',':'))
        v[i+1]=str(x)
    return v
def hashed(args,v):
    need(re.fullmatch(r'SHA256=[0-9a-f]{64}',v) is not None,'hash missing')
def train():
    # Separate generated training set, never the timed 1080p30 evaluation.
    with acquire():
        encode.preflight()
        need(not (ROOT/'train/complete').exists(),'training already finished')
        with Session('xtrain')as s:
            for src,n,t,crf in [('testsrc2=size=1280x720:rate=24',240,8,19),
                         ('testsrc2=size=960x540:rate=48',192,4,26),
                         ('smptebars=size=720x576:rate=25',60,4,24)]:
                s.rest(.5,lambda q:q['C']<64)
                args=alter(ff('train'),i=src,frames_v=n,threads=t,crf=crf)
                j=s.run(args,timeout=140,validator=hashed,decode=encode.decode)
                s.record(job=j)
                print(src,round(j['end']-j['begin'],2),flush=True)
            s.rest(.5,lambda q:q['C']<64)
            files=list((ROOT/'train/profiles').rglob('*.gcda'))
            need(len(files)>20,'profile incomplete')
            s.done()
            (ROOT/'train/complete').write_text(s.folder.name+'\n')
            print(len(files),'profile data files')
def test(kinds,frames=480):
    with acquire():
        encode.preflight()
        trials=['system']+kinds
        replies={}
        with Session('xscreen')as s:
            for mode in trials+trials[::-1]:
                args=alter(ff(mode),frames_v=frames)
                s.rest(1.8,lambda q:q['C']<64)
                j=s.run(args,timeout=32,validator=hashed,decode=encode.decode)
                if not replies:expected=j['output']
                agrees=j['output']==expected
                duration=j['end']-j['begin']
                replies.setdefault(mode,[]).append(round(duration,4))
                print(mode,round(duration,3),'s','match' if agrees else 'REJECTED',flush=True)
                s.record(mode=mode,job=j,match=agrees,frames=frames)
            s.rest(.3,lambda q:q['C']<63)
            s.done()
        print(replies)
def measured(mode):
    need(mode in BUILDS,'unknown build')
    with acquire():
        encode.preflight()
        with Session('xmeasure')as s:
            for label in 'ABBABAAB':
                which='system'if label=='A'else mode
                args=ff(which)
                s.rest(3.2,lambda q:q['C']<62)
                j=s.run(args,timeout=23,validator=hashed,decode=encode.decode)
                need(j['output']==encode.KNOWN,'output differs from December 12')
                s.rest(max(7.14,j['begin']+24.16-clock()))
                row=dict(mode=which,job=j,label=label)
                metrics=stats(row,s.rows)
                s.record(**row,stats=metrics)
                print(which,*(f'{k}={v:.2f}'for k,v in metrics.items()),flush=True)
            s.rest(0,lambda q:q['C']<64)
            s.done()
    report(s.folder)
def stats(r,m):
    v=r['job']
    need(v['output']==encode.KNOWN and v['argv'][-len(encode.FF):]==encode.FF,'unmatched input')
    a=v['begin'];b=v['end']
    need(all(tuple(q['maximum'])==BASE and q['request']==2100000 for q in m if a<=q['t']<=b),'limits')
    whole=window(m,a,b+7);flat=window(m,a,a+24);pre=window(m,a-2.5,a)
    need(whole['updates']>=10 and flat['updates']>=10,'meter')
    return dict(s=b-a,J=whole['J'],fixed_J=flat['J'],idle_W=pre['W'],peak_C=max(whole['peak'],flat['peak']))
def report(p):
    rows,m=records(p)
    need(''.join(v['label']for v in rows)=='ABBABAAB','order')
    out={}
    for r in rows:
        x=stats(r,m)
        need(r['stats']==x,'energy')
        out.setdefault(r['mode'],[]).append(x)
    result=dict(medians={k:medians(v)for k,v in out.items()},cases=out)
    print(result['medians'])
    (p/'report.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':
    signals()
    mode=sys.argv[1]
    if mode=='train':train()
    elif mode=='screen':test(sys.argv[2:] or BUILDS)
    elif mode=='measure':measured(sys.argv[2])
    elif mode=='report':report(Path(sys.argv[2]))
    else:raise SystemExit('unknown')
