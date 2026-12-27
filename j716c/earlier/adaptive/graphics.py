"""Run the original off-screen EGL cases. No window, driver change or saved framebuffer."""
from pathlib import Path
import argparse,collections,json,math,os,statistics as st,sys,time
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from trial import need,c,lab,capture,sha,line,recover
GL=lab.BENCH.with_name('glbench')
REFERENCE=lab.READOUT.with_name('graphics.json')
MODES=dict(draws='draw_calls',upload='tex_upload',alu='alu',fill='fill_blend',readback='readback')
GOLD=json.loads(REFERENCE.read_bytes())['metrics']
PIN='55c512426d5903cc8d23e5c53d3b2b59141eeaaba6e152af37c34afb5e031267'
CHOICES={'S':('S',None),'H':('H',None),'T':('H','true'),'N':('H','false'),
         'P':('H',None),'R':('H',None)}
MASK={'P':'15','R':'14,15'}
TOOL='/usr/bin/taskset'
AFF_PIN='9f270b650e33fc39d1806efbfa46bec47c0866dbf5c1d2ade0bc43b0fcd4d64c'
def command(kind,label):
    need(kind in MODES and label in CHOICES,'unsupported graphics option')
    if label in MASK:
        need(kind in ('draws','upload','readback') and sha(TOOL)==AFF_PIN,'unsupported placement')
        return [TOOL,'-c',MASK[label],str(GL),kind]
    return [str(GL),kind]
def validate(job,kind,label='H'):
    need(job['argv']==command(kind,label),'wrong program or case')
    head,row=map(json.loads,job['value'].splitlines())
    key=MODES[kind]
    need(head['bench']=='glbench-info' and 'Apple' in head['renderer'] and
         not any(x in head['renderer'].lower() for x in ('softpipe','llvmpipe','software')),'hardware required')
    need(row['bench']=='glbench' and row['size']=='2592x1458' and row['test']==key and
         row['unit']==GOLD[key]['unit'] and row['iterations']>0 and
         2<=row['seconds']<=job['end']-job['begin']+.001 and math.isfinite(row['value']) and row['value']>0,
         'graphics validation')
    return head,row
def cases(labels,modes,count):
    need(1<=count<=6 and labels and len(labels)<=6 and set(labels)<=set(CHOICES) and
         modes and set(modes)<=set(MODES),'unknown protocol')
    for rep in range(count):
        for kind in modes[::(-1 if rep%2 else 1)]:
            for tag in labels[::(-1 if (rep+modes.index(kind))%2 else 1)]:
                yield rep,kind,tag
def measure(event,trace):
    j=event['job']
    head,row=validate(j,event['kind'],event['label'])
    ref=GOLD[row['test']]['median']
    a,b=j['begin'],j['end']
    d=[v for v in trace if a<v['t']<b]
    tail=lab.window(trace,a,b+6)
    code,choice=CHOICES[event['label']]
    need(event['clean'] and choice==event['option'] and len(d)>=12 and all(v['mode']==code for v in d),'mode')
    if code=='S':need(all(x['high']==[1992,1992,1980] and x['request']==2100 for x in d),'stock changed')
    rec=recover(trace,a,b)
    need(rec['restored_s'] is not None and tail['updates']>=5,'incomplete measurement')
    return dict(rate=row['value'],mac=ref,pct_of_mac=row['value']*100/ref,s=b-a,
                J=tail['J'],W=tail['W'],C=tail['peak'],base_W=lab.window(trace,a-3,a)['W'],
                cpu=st.mean(v['busy']for v in d),
                counter_advanced=int(len({v['gpu_ns']for v in d if v['gpu_ns'] is not None})>1),
                pinned_pct=100*st.mean(q['high']==q['low']for q in d),
                raised_pct=100*st.mean(q['high'][0]>1992 for q in d),**rec)
def run(labels,modes,count):
    schedule=list(cases(labels,modes,count))
    for _,kind,label in schedule:command(kind,label)
    need(sha(GL)==PIN,'graphics benchmark changed')
    need(not set(('LIBGL_ALWAYS_SOFTWARE','MESA_LOADER_DRIVER_OVERRIDE','GLB_W','GLB_H','mesa_glthread',
                  'MESA_GL_VERSION_OVERRIDE','LD_LIBRARY_PATH','LD_PRELOAD')).intersection(os.environ),
         'renderer override')
    with capture('graphics') as r:
        r.limit=77
        folder=r.folder
        line(r.log,event='plan',modes=modes,labels=labels,count=count,digest=PIN,mac=sha(REFERENCE))
        for i,kind,tag in schedule:
            code,setting=CHOICES[tag]
            env=dict(os.environ)
            if setting:env['mesa_glthread']=setting
            r.settle(code,6,56)
            start=max(0,len(r.obs)-46)
            j=r.run(command(kind,tag),35,env=env,reject=b'glbench: GL error')
            r.wait(6.15,lambda q:q['request']==q['applied']==2100)
            e=dict(event='egl',kind=kind,code=code,label=tag,option=setting,job=j,rep=i,clean=True)
            data=measure(e,r.obs[start:])
            line(r.log,**e,metrics=data)
            print(i,kind,tag,*(f'{k}={data[k]:.2f}'for k in ('rate','pct_of_mac','C','J','cpu','raised_pct')),
                  flush=True)
    report(folder)
def report(folder):
    first,plan,*events,last=map(json.loads,(folder/'events.jsonl').read_bytes().splitlines())
    receipt=json.loads((folder/'complete').read_bytes())
    trace=list(map(json.loads,(folder/'data.jsonl').read_bytes().splitlines()))
    need(first['event']=='begin' and last['event']=='restored' and first['original']==last['mode'] and
         first['level']==last['level'] and plan['digest']==PIN and plan['mac']==sha(REFERENCE) and
         all(first['service'][k]==receipt[k]for k in ('MainPID','NRestarts')),'source or service')
    need(all(q['ac'] and q['panel']==trace[0]['panel']>0 and max(q['C'],q['temp'])<77 and
              not any(q['events'].get(k)for k in ('down','hard','sensor-lost')) for q in trace),'environment')
    by=collections.defaultdict(list)
    head=None
    for e,expected in zip((x for x in events if x['event']=='egl'),
                          cases(plan['labels'],plan['modes'],plan['count']),strict=True):
        need((e['rep'],e['kind'],e['label'])==expected,'order')
        current,_=validate(e['job'],e['kind'],e['label'])
        if head is None:head=current
        need(head==current,'renderer changed')
        stats=measure(e,trace)
        need(stats==e['metrics'],'different integration')
        by[e['kind']+'-'+e['label']].append(stats)
    totals={key:{k:st.median(v[k] for v in group if v[k] is not None)
                 for k in group[0] if any(v[k] is not None for v in group)} for key,group in by.items()}
    result=dict(renderer=head,plan=plan,observations=by,metrics=totals,peak_C=max(v['C']for v in trace),
                sources={n:sha(folder/n)for n in ('complete','events.jsonl','data.jsonl')})
    (folder/'report.json').write_text(json.dumps(result,allow_nan=False,indent=2)+'\n')
    for key,r in totals.items():print(key,r['rate'],round(r['pct_of_mac'],1),'%',round(r['C'],2),'C')
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--report',type=Path)
    p.add_argument('--cases',default=','.join(MODES))
    p.add_argument('--order',default='SH')
    p.add_argument('--rounds',type=int,default=3)
    o=p.parse_args()
    if o.report:report(o.report)
    else:run(o.order,o.cases.split(','),o.rounds)
