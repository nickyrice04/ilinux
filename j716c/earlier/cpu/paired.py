"""Verify the on-demand experiment and compare each triplet with its own control."""
import sys
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from analyze import records,window,need,st,os,json
from combined import replay,MODES
def paired(path):
    table=replay(path)
    rows,m=records(path)
    latest=None
    for r in rows:
        if r['label']=='A':continue
        events=r['events']
        if latest is not None:need(events[0][1]-latest>=21,'short cooldown')
        latest=events[-1][1]
        need(latest-events[0][1]<23,'long high request')
    out={}
    for k in ('B','C'):
        key=MODES[k]
        med=table['medians']
        changes=table['block_changes']
        obj={'ratio_of_medians':{},'blocks_lower':{},'median_of_block_differences':{},'differences':{}}
        for field in ('seconds','job_J','fixed_J'):
            v=[y[k][field]for y in changes]
            obj['ratio_of_medians'][field]=med[key][field]/med['2100'][field]
            obj['blocks_lower'][field]=sum(1 for x in v if x<0)
            obj['median_of_block_differences'][field]=st.median(v)
            obj['differences'][field]=v
        # Estimate the sensitivity to unequal desktop power. This is a separate,
        # noisy subtraction based on the observed 2.5 s before each encode.
        fixed_minus_idle={};tail_by_label={}
        for level in ['2100',key]:
            series=table['values'][level]
            fixed_minus_idle[level]=[row['fixed_J']-24*row['pre_W']for row in series]
            jobs=[r['job']for r in rows if r['mode']==level]
            tail_by_label[level]=[window(m,j['begin'],j['end']+6)['J']for j in jobs]
        obj['fixed_minus_pre_W_times_24']=fixed_minus_idle
        obj['job_plus_6s']=tail_by_label
        out[key]=obj
        print(key)
        for field in ('seconds','job_J','fixed_J'):
            print(field,round(100*(obj['ratio_of_medians'][field]-1),2),'% change',
                 obj['blocks_lower'][field],'of 4 lower',[round(x,2)for x in obj['differences'][field]])
    result=dict(count=len(rows),groups=out,source=path.name,peak_C=max(q['C']for q in m),
        sample_count=len(m),panel=m[0]['panel'],output_hashes=len(set(r['job']['output']for r in rows)))
    tmp=path/'paired.new'
    with tmp.open('x')as f:json.dump(result,f,indent=2,allow_nan=False)
    tmp.replace(path/'paired.json')
    return result
if __name__=='__main__':
    os.umask(0o077)
    folder=Path(sys.argv[1]).resolve(strict=True)
    need(folder.parent==D/'runs' and folder.name.startswith('combined-'),'local data only')
    paired(folder)
