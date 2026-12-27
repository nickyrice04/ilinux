"""Independent stock-clock holdout using the earlier Mac/Linux encoding comparison protocol."""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from lab import *
import encode
from analyze import records,medians
sys.path.insert(0,str(HOME/'eyelinux/benchmarks/match/video'))
from video import encode_args
CLI=str(HOME/'.local/bin/eyelinux-ffmpeg')
SOURCE=HOME/'eyelinux/build/match/raw/e1-encoding/events.jsonl'
HASH='8416928d9ee5af6d60234c106f63b3b2858dd00b44aeb5f61fa92b21a6b62bea'
def ref():
    entries=[e for e in map(json.loads,SOURCE.read_text().splitlines()) if e['event']=='quality' and 'encode-cpu-'in e['name']]
    need(len(entries)==4 and all(e['frames']==1440 and e['sha256']==HASH for e in entries),'original video reference')
    return entries
def empty(x):return x.decode('ascii').strip()
def checked(cmd,v):need(not v and cmd[1:]==encode_args('cpu',cmd[-1]),'output options or log changed')
def metrics(row,m):
    j=row['job'];command=j['argv']
    checked(command,j['output'])
    need(command[0]==(CLI if row['label']=='B'else '/usr/bin/ffmpeg')and row['sha256']==HASH,'program or hash')
    a=j['begin'];b=j['end']
    need(4<b-a<10 and all(tuple(x['maximum'])==BASE and x['request']==2100000 for x in m if a<=x['t']<=a+12),'limits or elapsed')
    job=window(m,a,b+4);fixed=window(m,a,a+12)
    need(job['updates']>5 and fixed['updates']>5,'meter')
    return dict(s=b-a,job_J=job['J'],fixed_J=fixed['J'],pre_W=window(m,a-2.5,a)['W'],peak_C=max(job['peak'],fixed['peak']))
def summary(folder):
    rows,m=records(folder)
    need(''.join(x['label']for x in rows)=='ABBABAAB','order')
    groups={'A':[],'B':[]}
    for row in rows:
        data=metrics(row,m)
        need(row['stats']==data,'holdout measurement')
        groups[row['label']].append(data)
    med={k:medians(v)for k,v in groups.items()}
    pairs=[{k:b[k]-a[k]for k in a}for a,b in zip(groups['A'],groups['B'])]
    doc=dict(medians=med,paired_differences=pairs,digest=HASH)
    for k in ('s','job_J','fixed_J'):
        a=med['A'][k];b=med['B'][k]
        print(k,'%.3f to %.3f   %.2f%% less, %d of 4 lower'%(a,b,100*(1-b/a),sum(x[k]<0 for x in pairs)))
    (folder/'report.json').write_text(json.dumps(doc,indent=2)+'\n')
    return doc
def run():
    with acquire():
        encode.preflight();ref()
        need(Path(CLI).resolve()==HERE/'ffmpeg.py','launcher changed')
        sp.run([CLI,'--check'],check=True,timeout=5)
        with Session('xholdout')as s:
            for label in 'ABBABAAB':
                with tempfile.TemporaryDirectory(dir=s.folder)as d:
                    out=Path(d)/'clip.h264'
                    cmd=[CLI if label=='B'else '/usr/bin/ffmpeg']+encode_args('cpu',out)
                    s.rest(3.4,lambda q:q['C']<62.5)
                    j=s.run(cmd,timeout=14,validator=checked,decode=empty)
                    s.rest(max(4.15,j['begin']+12.15-clock()))
                    h=hashlib.sha256(out.read_bytes()).hexdigest()
                    need(h==HASH,'new output differs from the earlier Linux reference')
                    info=dict(label=label,job=j,sha256=h)
                    vals=metrics(info,s.rows)
                    print(label,*(round(vals[k],2)for k in ('s','job_J','fixed_J','peak_C')),flush=True)
                    s.record(**info,stats=vals)
            s.rest(.1,lambda q:q['C']<64);s.done()
    summary(s.folder)
if __name__=='__main__':
    signals()
    if len(sys.argv)>1:
        path=Path(sys.argv[1]).resolve(strict=True)
        need(path.parent==D/'runs' and path.name.startswith('xholdout-'),'local data only')
        summary(path)
    else:run()
